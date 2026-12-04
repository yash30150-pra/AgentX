"""Synchronous, idempotent processing for a single stored document."""
from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, or_, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Document, DocumentChunk
from app.services.document_chunking_service import ChunkingConfigurationError, DocumentTextChunk, chunk_extraction_result
from app.services.embedding_service import ChunkEmbedding, EmbeddingServiceError, generate_chunk_embeddings
from app.services.supabase_storage_service import (
    SupabaseStorageError,
    SupabaseStorageService,
)
from app.services.text_extraction_service import ExtractionResult, TextExtractionError, extract_text

logger = logging.getLogger(__name__)


class DocumentProcessingError(RuntimeError):
    """Safe processing failure; original exceptions are retained as causes."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class DocumentProcessingResult:
    document_id: UUID
    status: str
    chunk_count: int
    embedding_model: str | None
    embedding_dimensions: int | None
    already_processed: bool = False


class ProcessingStorage(Protocol):
    def downloaded_object(self, object_key: str, *, expected_prefix: str) -> AbstractContextManager[Path]: ...


Extractor = Callable[[Path, str], ExtractionResult]
Chunker = Callable[[ExtractionResult], list[DocumentTextChunk]]
Embedder = Callable[[list[DocumentTextChunk]], list[ChunkEmbedding]]


def process_document(
    db: Session,
    document_id: UUID,
    user_id: UUID,
    *,
    storage: ProcessingStorage | None = None,
    extractor: Extractor = extract_text,
    chunker: Chunker = chunk_extraction_result,
    embedder: Embedder = generate_chunk_embeddings,
    settings: Settings | None = None,
) -> DocumentProcessingResult:
    """Process one owner-scoped document without persisting partial chunks."""
    settings = settings or get_settings()
    document = _load_owned_document(db, document_id, user_id)
    # Snapshot only the trusted fields required by external work before the
    # claim commit expires ORM instances. No DB transaction is needed while
    # downloading, extracting or calling the embedding provider.
    storage_path = document.storage_path
    expected_size = document.size_bytes
    expected_checksum = document.checksum_sha256
    claim_token = uuid.uuid4()
    ready_result = _claim_document_for_processing(db, document, user_id, settings, claim_token)
    if ready_result is not None:
        return ready_result

    try:
        expected_prefix = f"users/{user_id}/documents/{document_id}/"
        if not storage_path.startswith(expected_prefix):
            raise DocumentProcessingError("storage_path_invalid", "The document source is unavailable.")
        document_format = _stored_document_format(storage_path)
        storage_service = storage or SupabaseStorageService.from_settings(settings)
        with storage_service.downloaded_object(storage_path, expected_prefix=expected_prefix) as temporary_path:
            _verify_source_file(temporary_path, expected_size, expected_checksum,
                                getattr(settings, "document_max_download_bytes", 10 * 1024 * 1024))
            extraction = extractor(temporary_path, document_format)
        chunks = chunker(extraction)
        if not chunks:
            raise DocumentProcessingError("no_meaningful_chunks", "The document has no extractable text to process.")
        embeddings = embedder(chunks)
        _validate_embedding_alignment(chunks, embeddings, settings)
        _persist_processed_chunks(db, document, chunks, embeddings, claim_token)
        return DocumentProcessingResult(
            document_id=document.id,
            status="ready",
            chunk_count=len(chunks),
            embedding_model=embeddings[0].embedding_model,
            embedding_dimensions=embeddings[0].embedding_dimensions,
        )
    except DocumentProcessingError as exc:
        _mark_document_failed(db, document, exc.code, claim_token, retryable=False)
        raise
    except SupabaseStorageError as exc:
        _mark_document_failed(db, document, "storage_download_failed", claim_token,
                              retryable=exc.code in {"storage_timeout", "storage_request_failed"},
                              backoff_seconds=getattr(settings, "document_processing_retry_backoff_seconds", 30))
        raise DocumentProcessingError("storage_download_failed", "Document storage is unavailable.") from exc
    except TextExtractionError as exc:
        _mark_document_failed(db, document, "text_extraction_failed", claim_token, retryable=False)
        raise DocumentProcessingError("text_extraction_failed", "Document text could not be extracted.") from exc
    except ChunkingConfigurationError as exc:
        _mark_document_failed(db, document, "document_chunking_failed", claim_token, retryable=False)
        raise DocumentProcessingError("document_chunking_failed", "Document text could not be prepared.") from exc
    except EmbeddingServiceError as exc:
        _mark_document_failed(db, document, "embedding_generation_failed", claim_token,
                              retryable=exc.code == "embedding_retries_exhausted",
                              backoff_seconds=getattr(settings, "document_processing_retry_backoff_seconds", 30))
        raise DocumentProcessingError("embedding_generation_failed", "Document embeddings could not be generated.") from exc
    except SQLAlchemyError as exc:
        _mark_document_failed(db, document, "chunk_persistence_failed", claim_token, retryable=True,
                              backoff_seconds=getattr(settings, "document_processing_retry_backoff_seconds", 30))
        raise DocumentProcessingError("chunk_persistence_failed", "Document processing results could not be saved.") from exc
    except Exception as exc:
        # Keep diagnostic logs free of text, vectors, credentials, and raw
        # provider data.  The raised cause remains available to server tooling.
        logger.error("document_processing_unexpected_failure", extra={"document_processing": {"error_type": type(exc).__name__}})
        _mark_document_failed(db, document, "document_processing_failed", claim_token, retryable=False)
        raise DocumentProcessingError("document_processing_failed", "Document processing failed.") from exc


def _load_owned_document(db: Session, document_id: UUID, user_id: UUID) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.user_id != user_id:
        raise DocumentProcessingError("document_not_found", "Document not found.")
    return document


def _claim_document_for_processing(
    db: Session, document: Document, user_id: UUID, settings: Settings, claim_token: UUID
) -> DocumentProcessingResult | None:
    if document.status == "ready":
        return DocumentProcessingResult(
            document_id=document.id,
            status="ready",
            chunk_count=_document_chunk_count(db, document.id),
            embedding_model=settings.gemini_embedding_model,
            embedding_dimensions=settings.gemini_embedding_dimensions,
            already_processed=True,
        )
    if document.status == "deleting":
        raise DocumentProcessingError("document_deleting", "Document is being deleted and cannot be processed.")
    if document.status not in {"queued", "failed", "processing"}:
        raise DocumentProcessingError("document_status_invalid", "Document cannot be processed in its current state.")

    statement = (
        update(Document)
        .where(
            Document.id == document.id,
            Document.user_id == user_id,
            Document.processing_attempts < getattr(settings, "document_processing_max_attempts", 3),
            or_(Document.status == "queued",
                (Document.status == "failed") & Document.processing_retryable.is_not(False)
                & or_(Document.processing_next_retry_at.is_(None), Document.processing_next_retry_at <= func.now()),
                (Document.status == "processing") & (Document.processing_lease_expires_at < func.now()),
                (Document.status == "processing") & Document.processing_lease_expires_at.is_(None)
                & Document.processing_token.is_(None)),
        )
        .values(status="processing", error_code=None, processing_token=claim_token,
                processing_retryable=None, processing_next_retry_at=None,
                processing_attempts=Document.processing_attempts + 1,
                processing_started_at=func.now(),
                processing_lease_expires_at=func.now() + timedelta(seconds=getattr(settings, "document_processing_lease_seconds", 900)))
    )
    result = db.execute(statement)
    if getattr(result, "rowcount", 0) != 1:
        db.rollback()
        _expire_all(db)
        current = _load_owned_document(db, document.id, user_id)
        if current.status == "ready":
            return DocumentProcessingResult(
                document_id=current.id,
                status="ready",
                chunk_count=_document_chunk_count(db, current.id),
                embedding_model=settings.gemini_embedding_model,
                embedding_dimensions=settings.gemini_embedding_dimensions,
                already_processed=True,
            )
        if current.status == "processing":
            raise DocumentProcessingError("document_processing_conflict", "Document processing is already in progress.")
        if current.status == "deleting":
            raise DocumentProcessingError("document_deleting", "Document is being deleted and cannot be processed.")
        if (current.processing_attempts or 0) >= getattr(settings, "document_processing_max_attempts", 3):
            raise DocumentProcessingError("document_retry_limit", "Document processing retry limit reached.")
        if current.status == "failed" and current.processing_retryable is False:
            raise DocumentProcessingError("document_retry_permanent", "This document cannot be retried automatically.")
        if current.status == "failed" and current.processing_next_retry_at is not None:
            raise DocumentProcessingError("document_retry_wait", "Document processing retry is not yet available.")
        raise DocumentProcessingError("document_status_invalid", "Document cannot be processed in its current state.")
    db.commit()  # Deliberately commit the claim before download/model work.
    return None


def _stored_document_format(storage_path: str) -> str:
    suffix = Path(storage_path).suffix.lower().lstrip(".")
    if suffix not in {"pdf", "docx", "txt", "csv", "xlsx"}:
        raise DocumentProcessingError("stored_format_unsupported", "The stored document format is not supported.")
    return suffix


def _verify_source_file(path: Path, expected_size: int, expected_checksum: str, max_bytes: int) -> None:
    """Verify the downloaded bytes match the validated upload without buffering."""
    digest = hashlib.sha256()
    total = 0
    try:
        with path.open("rb") as source:
            while block := source.read(64 * 1024):
                total += len(block)
                if total > max_bytes:
                    raise DocumentProcessingError("document_source_invalid", "The stored document failed integrity validation.")
                digest.update(block)
    except OSError as exc:
        raise DocumentProcessingError("document_source_invalid", "The stored document failed integrity validation.") from exc
    if total != expected_size or not isinstance(expected_checksum, str) or not hmac.compare_digest(digest.hexdigest(), expected_checksum):
        raise DocumentProcessingError("document_source_invalid", "The stored document failed integrity validation.")


def _validate_embedding_alignment(
    chunks: list[DocumentTextChunk], embeddings: list[ChunkEmbedding], settings: Settings) -> None:
    if len(chunks) != len(embeddings):
        raise DocumentProcessingError("embedding_response_mismatch", "Document embeddings were incomplete.")
    for chunk, embedding in zip(chunks, embeddings, strict=True):
        if (
            embedding.chunk_index != chunk.chunk_index
            or embedding.embedding_dimensions != settings.gemini_embedding_dimensions
            or embedding.embedding_model != settings.gemini_embedding_model
            or len(embedding.embedding) != settings.gemini_embedding_dimensions
        ):
            raise DocumentProcessingError("embedding_response_mismatch", "Document embeddings were invalid.")


def _persist_processed_chunks(
    db: Session, document: Document, chunks: list[DocumentTextChunk], embeddings: list[ChunkEmbedding], claim_token: UUID
) -> None:
    locked = (db.query(Document).filter(
        Document.id == document.id, Document.user_id == document.user_id,
        Document.status == "processing", Document.processing_token == claim_token,
        Document.processing_lease_expires_at > func.now(),
    ).with_for_update().one_or_none())
    if locked is None:
        raise DocumentProcessingError("document_claim_lost", "The processing claim has expired or is no longer valid.")
    # This scoped delete is intentional: it removes only stale/partial chunks
    # for this document before a retry writes its replacement set.
    db.query(DocumentChunk).filter_by(document_id=document.id).delete(synchronize_session=False)
    records = [
        DocumentChunk(
            document_id=document.id,
            chunk_index=chunk.chunk_index,
            content=chunk.text,
            content_hash=hashlib.sha256(chunk.text.encode("utf-8")).hexdigest(),
            source_metadata=chunk.source_metadata,
            embedding_model=embedding.embedding_model,
            embedding_dimensions=embedding.embedding_dimensions,
            embedding=embedding.embedding,
        )
        for chunk, embedding in zip(chunks, embeddings, strict=True)
    ]
    db.add_all(records)
    locked.status = "ready"
    locked.error_code = None
    locked.processing_token = None
    locked.processing_lease_expires_at = None
    locked.processing_completed_at = func.now()
    locked.processing_retryable = None
    locked.processing_next_retry_at = None
    db.commit()


def _mark_document_failed(db: Session, document: Document, error_code: str, claim_token: UUID,
                          *, retryable: bool = True, backoff_seconds: int = 0) -> None:
    try:
        db.rollback()
        _expire_all(db)
        db.execute(update(Document).where(
            Document.id == document.id, Document.status == "processing",
            Document.processing_token == claim_token,
            Document.processing_lease_expires_at > func.now(),
        ).values(status="failed", error_code=error_code, processing_token=None, processing_lease_expires_at=None,
                 processing_retryable=retryable,
                 processing_next_retry_at=(func.now() + timedelta(seconds=backoff_seconds)) if retryable else None))
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("document_processing_failure_status_unavailable", extra={"document_processing": {"error_type": type(exc).__name__}})


def _expire_all(db: Session) -> None:
    expire_all = getattr(db, "expire_all", None)
    if callable(expire_all):
        expire_all()


def _document_chunk_count(db: Session, document_id: UUID) -> int:
    return db.query(DocumentChunk).filter_by(document_id=document_id).count()
