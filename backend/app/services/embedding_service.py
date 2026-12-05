"""Standalone, validated Gemini embeddings for document text chunks."""
from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from numbers import Real
from typing import Protocol

from google import genai
from google.genai import types

from app.core.config import Settings, get_settings
from app.services.document_chunking_service import DocumentTextChunk
from app.services.gemini_service import _gemini_failure_details

logger = logging.getLogger(__name__)


class EmbeddingServiceError(RuntimeError):
    """Safe application-level embedding failure with a stable error code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class EmbeddingConfigurationError(EmbeddingServiceError):
    pass


class EmbeddingUpstreamError(EmbeddingServiceError):
    pass


class EmbeddingValidationError(EmbeddingServiceError):
    pass


@dataclass(frozen=True)
class ChunkEmbedding:
    chunk_index: int
    embedding: list[float]
    embedding_dimensions: int
    embedding_model: str


class EmbeddingModels(Protocol):
    def embed_content(self, *, model: str, contents: list[types.Content], config: types.EmbedContentConfig) -> object: ...


class EmbeddingClient(Protocol):
    models: EmbeddingModels


def generate_chunk_embeddings(
    chunks: Sequence[DocumentTextChunk],
    *,
    settings: Settings | None = None,
    client: EmbeddingClient | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[ChunkEmbedding]:
    """Generate one independent, validated vector for each input chunk.

    The service sends a distinct SDK ``Content`` object for every chunk rather
    than relying on string-list coercion.  The Gemini SDK guarantees the
    response embeddings are in the same order as request contents; response
    counts and vectors are still verified before the association is returned.
    """
    settings = settings or get_settings()
    if not chunks:
        return []
    _validate_settings(settings)
    _validate_chunks(chunks)

    try:
        embedding_client = client or genai.Client(api_key=settings.gemini_api_key,http_options=types.HttpOptions(timeout=getattr(settings,"gemini_timeout_ms",30000)))
    except Exception as exc:
        _log_provider_failure(exc, operation="client_initialization", attempt=0)
        raise EmbeddingConfigurationError("embedding_client_unavailable", "Embedding service configuration is unavailable.") from exc

    try:
        results: list[ChunkEmbedding] = []
        batch_size = settings.embedding_batch_size
        for batch_start in range(0, len(chunks), batch_size):
            batch = chunks[batch_start : batch_start + batch_size]
            response = _embed_batch_with_retries(embedding_client, batch, settings, sleep)
            vectors = _extract_vectors(response, expected_count=len(batch), dimensions=settings.gemini_embedding_dimensions)
            results.extend(
                ChunkEmbedding(
                    chunk_index=chunk.chunk_index,
                    embedding=vector,
                    embedding_dimensions=settings.gemini_embedding_dimensions,
                    embedding_model=settings.gemini_embedding_model,
                )
                for chunk, vector in zip(batch, vectors, strict=True)
            )
        return results

    finally:
        if client is None: _close_client(embedding_client)


def _validate_settings(settings: Settings) -> None:
    if not getattr(settings, "gemini_api_key", None):
        raise EmbeddingConfigurationError("gemini_api_key_missing", "Gemini embedding credentials are not configured.")
    if not getattr(settings, "gemini_embedding_model", None):
        raise EmbeddingConfigurationError("embedding_model_missing", "Gemini embedding model is not configured.")
    dimensions = getattr(settings, "gemini_embedding_dimensions", None)
    if not isinstance(dimensions, int) or isinstance(dimensions, bool) or dimensions <= 0:
        raise EmbeddingConfigurationError("embedding_dimensions_invalid", "Embedding dimensions are not configured correctly.")
    batch_size = getattr(settings, "embedding_batch_size", None)
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size <= 0:
        raise EmbeddingConfigurationError("embedding_batch_size_invalid", "Embedding batch size must be positive.")
    retries = getattr(settings, "embedding_max_retries", None)
    if not isinstance(retries, int) or isinstance(retries, bool) or retries < 0:
        raise EmbeddingConfigurationError("embedding_retry_limit_invalid", "Embedding retry limit is invalid.")


def _validate_chunks(chunks: Sequence[DocumentTextChunk]) -> None:
    for chunk in chunks:
        text = getattr(chunk, "text", None)
        if not isinstance(text, str) or not text.strip():
            raise EmbeddingValidationError("invalid_chunk", "A document chunk is empty or invalid.")
        index = getattr(chunk, "chunk_index", None)
        if not isinstance(index, int) or isinstance(index, bool):
            raise EmbeddingValidationError("invalid_chunk", "A document chunk is invalid.")


def _embed_batch_with_retries(
    client: EmbeddingClient,
    batch: Sequence[DocumentTextChunk],
    settings: Settings,
    sleep: Callable[[float], None],
    *,
    query_mode: bool = False,
) -> object:
    contents = [types.Content(parts=[types.Part(text=(f"task: search result | query: {chunk.text}" if query_mode else f"title: none | text: {chunk.text}"))]) for chunk in batch]
    config = types.EmbedContentConfig(output_dimensionality=settings.gemini_embedding_dimensions)
    for attempt in range(settings.embedding_max_retries + 1):
        try:
            return client.models.embed_content(model=settings.gemini_embedding_model, contents=contents, config=config)
        except Exception as exc:
            details = _gemini_failure_details(exc)
            retryable = bool(details["retryable"])
            _log_provider_failure(exc, operation="embed_content", attempt=attempt, retryable=retryable)
            if not retryable:
                raise EmbeddingUpstreamError("embedding_request_failed", "Gemini embedding request failed.") from exc
            if attempt >= settings.embedding_max_retries:
                raise EmbeddingUpstreamError("embedding_retries_exhausted", "Gemini embedding service is temporarily unavailable.") from exc
            sleep(_backoff_seconds(attempt))
    raise AssertionError("Embedding retry loop should always return or raise.")


def generate_query_embedding(
    query: str, *, settings: Settings | None = None, client: EmbeddingClient | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[float]:
    """Embed a single retrieval query using the Embedding 2 query format."""
    settings = settings or get_settings()
    _validate_settings(settings)
    if not isinstance(query, str) or not query.strip() or len(query) > 10000:
        raise EmbeddingValidationError("invalid_query", "The search query is empty or too long.")
    # The older Gemini embedding model uses task_type instead of text prefixes.
    # Refuse incompatible models rather than silently mixing vector spaces.
    if settings.gemini_embedding_model != "gemini-embedding-2":
        raise EmbeddingConfigurationError("query_model_unsupported", "The configured embedding model is not supported for search queries.")
    try:
        embedding_client = client or genai.Client(api_key=settings.gemini_api_key,http_options=types.HttpOptions(timeout=getattr(settings,"gemini_timeout_ms",30000)))
    except Exception as exc:
        _log_provider_failure(exc, operation="client_initialization", attempt=0)
        raise EmbeddingConfigurationError("embedding_client_unavailable", "Embedding service configuration is unavailable.") from exc
    try:
        chunk = DocumentTextChunk(chunk_index=0, text=query, source_metadata={}, character_count=len(query))
        response = _embed_batch_with_retries(embedding_client, [chunk], settings, sleep, query_mode=True)
        return _extract_vectors(response, expected_count=1, dimensions=settings.gemini_embedding_dimensions)[0]

    finally:
        if client is None: _close_client(embedding_client)


def _extract_vectors(response: object, *, expected_count: int, dimensions: int) -> list[list[float]]:
    embeddings = getattr(response, "embeddings", None)
    if not isinstance(embeddings, (list, tuple)) or len(embeddings) != expected_count:
        raise EmbeddingValidationError("embedding_response_mismatch", "Gemini embedding response was incomplete or invalid.")
    vectors: list[list[float]] = []
    for item in embeddings:
        vector = getattr(item, "values", None)
        if not isinstance(vector, (list, tuple)) or len(vector) != dimensions:
            raise EmbeddingValidationError("embedding_vector_invalid", "Gemini embedding response contained an invalid vector.")
        values: list[float] = []
        for value in vector:
            if not isinstance(value, Real) or isinstance(value, bool) or not math.isfinite(value):
                raise EmbeddingValidationError("embedding_vector_invalid", "Gemini embedding response contained an invalid vector.")
            values.append(float(value))
        vectors.append(values)
    return vectors


def _backoff_seconds(attempt: int) -> float:
    return 0.25 * (attempt + 1)


def _log_provider_failure(error: Exception, *, operation: str, attempt: int, retryable: bool | None = None) -> None:
    details = _gemini_failure_details(error)
    details.update({"operation": operation, "attempt": attempt})
    if retryable is not None:
        details["retryable"] = retryable
    # Diagnostics contain provider categories/codes only; never the source
    # text, request headers, key, or raw provider response body.
    logger.warning("gemini_embedding_failure", extra={"embedding_failure": details})


def _close_client(client):
    try:
        client.close()
    except Exception:
        logger.warning('gemini_embedding_client_close_failed')
