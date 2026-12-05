import math
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services import embedding_service
from app.services.document_chunking_service import DocumentTextChunk


def vector(value: float = 0.25):
    return [value] * 768


def chunk(index: int, text: str = "document content") -> DocumentTextChunk:
    return DocumentTextChunk(index, text, {"sources": [{"format": "txt"}]}, len(text))


class ProviderError(Exception):
    def __init__(self, status_code: int, code: str):
        self.status_code = status_code
        self.code = code
        super().__init__("provider error containing api-key-secret and private document text")


class FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def embed_content(self, *, model, contents, config):
        self.calls.append((model, contents, config))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class EmbeddingServiceTests(unittest.TestCase):
    def test_owned_sdk_clients_close_after_success_and_validation_failure(self):
        for invalid in (False,True):
            response=SimpleNamespace(embeddings=None if invalid else [SimpleNamespace(values=vector())])
            client=SimpleNamespace(models=FakeModels([response]),close=Mock())
            with patch.object(embedding_service.genai,'Client',return_value=client):
                if invalid:
                    with self.assertRaises(embedding_service.EmbeddingValidationError):embedding_service.generate_query_embedding('Synthetic question',settings=self.settings)
                else:embedding_service.generate_query_embedding('Synthetic question',settings=self.settings)
            client.close.assert_called_once()
    def setUp(self):
        self.settings = SimpleNamespace(
            gemini_api_key="not-for-logs",
            gemini_embedding_model="gemini-embedding-2",
            gemini_embedding_dimensions=768,
            embedding_batch_size=10,
            embedding_max_retries=2,
        )

    @staticmethod
    def response(*vectors):
        return SimpleNamespace(embeddings=[SimpleNamespace(values=item) for item in vectors])

    def service(self, responses):
        models = FakeModels(responses)
        return SimpleNamespace(models=models), models

    def test_single_chunk_embedding_uses_explicit_content_document_format(self):
        client, models = self.service([self.response(vector())])
        result = embedding_service.generate_chunk_embeddings([chunk(3, "exact source text")], settings=self.settings, client=client)
        self.assertEqual(result[0].chunk_index, 3)
        self.assertEqual(result[0].embedding_dimensions, 768)
        self.assertEqual(result[0].embedding_model, "gemini-embedding-2")
        self.assertEqual(len(result[0].embedding), 768)
        sent = models.calls[0][1]
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].parts[0].text, "title: none | text: exact source text")
        self.assertEqual(models.calls[0][2].output_dimensionality, 768)

    def test_multiple_independent_embeddings_preserve_input_order(self):
        client, models = self.service([self.response(vector(0.1), vector(0.2))])
        result = embedding_service.generate_chunk_embeddings([chunk(9, "first"), chunk(2, "second")], settings=self.settings, client=client)
        self.assertEqual([item.chunk_index for item in result], [9, 2])
        self.assertEqual([item.embedding[0] for item in result], [0.1, 0.2])
        self.assertEqual(len(models.calls[0][1]), 2)

    def test_query_embedding_uses_asymmetric_search_prefix(self):
        client, models = self.service([self.response(vector())])
        result = embedding_service.generate_query_embedding("Find a policy", settings=self.settings, client=client)
        self.assertEqual(len(result), 768)
        self.assertEqual(models.calls[0][1][0].parts[0].text, "task: search result | query: Find a policy")
        self.assertIsNone(models.calls[0][2].task_type)

    def test_query_embedding_rejects_incompatible_model(self):
        self.settings.gemini_embedding_model = "gemini-embedding-001"
        with self.assertRaises(embedding_service.EmbeddingConfigurationError) as raised:
            embedding_service.generate_query_embedding("test", settings=self.settings)
        self.assertEqual(raised.exception.code, "query_model_unsupported")

    def test_multiple_batches_are_ordered(self):
        self.settings.embedding_batch_size = 2
        client, models = self.service([self.response(vector(0.1), vector(0.2)), self.response(vector(0.3))])
        result = embedding_service.generate_chunk_embeddings([chunk(0), chunk(1), chunk(2)], settings=self.settings, client=client)
        self.assertEqual([item.embedding[0] for item in result], [0.1, 0.2, 0.3])
        self.assertEqual([len(call[1]) for call in models.calls], [2, 1])

    def test_empty_input_returns_without_client_or_credentials(self):
        missing = SimpleNamespace()
        self.assertEqual(embedding_service.generate_chunk_embeddings([], settings=missing), [])

    def test_missing_api_key_and_invalid_batch_size_are_safe(self):
        missing = SimpleNamespace(**self.settings.__dict__)
        missing.gemini_api_key = None
        with self.assertRaises(embedding_service.EmbeddingConfigurationError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=missing)
        self.assertEqual(raised.exception.code, "gemini_api_key_missing")

        invalid = SimpleNamespace(**self.settings.__dict__)
        invalid.embedding_batch_size = 0
        with self.assertRaises(embedding_service.EmbeddingConfigurationError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=invalid)
        self.assertEqual(raised.exception.code, "embedding_batch_size_invalid")

    def test_missing_response_and_wrong_dimensions_are_rejected(self):
        client, _ = self.service([SimpleNamespace(embeddings=None)])
        with self.assertRaises(embedding_service.EmbeddingValidationError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client)
        self.assertEqual(raised.exception.code, "embedding_response_mismatch")

        client, _ = self.service([self.response([0.0] * 767)])
        with self.assertRaises(embedding_service.EmbeddingValidationError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client)
        self.assertEqual(raised.exception.code, "embedding_vector_invalid")

    def test_non_numeric_nan_and_infinite_vectors_are_rejected(self):
        for invalid_value in ("0.1", math.nan, math.inf, -math.inf):
            bad_vector = vector()
            bad_vector[7] = invalid_value
            client, _ = self.service([self.response(bad_vector)])
            with self.assertRaises(embedding_service.EmbeddingValidationError) as raised:
                embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client)
            self.assertEqual(raised.exception.code, "embedding_vector_invalid")

    def test_rate_limit_and_transient_failures_retry_without_real_sleep(self):
        rate_limited = ProviderError(429, "RESOURCE_EXHAUSTED")
        client, models = self.service([rate_limited, self.response(vector())])
        sleep = Mock()
        result = embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client, sleep=sleep)
        self.assertEqual(len(result), 1)
        self.assertEqual(len(models.calls), 2)
        sleep.assert_called_once_with(0.25)

        temporary = ProviderError(503, "UNAVAILABLE")
        client, models = self.service([temporary, self.response(vector())])
        embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client, sleep=Mock())
        self.assertEqual(len(models.calls), 2)

    def test_authentication_failure_is_not_retried_and_exhaustion_is_safe(self):
        authentication = ProviderError(401, "UNAUTHENTICATED")
        client, models = self.service([authentication])
        with self.assertRaises(embedding_service.EmbeddingUpstreamError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client, sleep=Mock())
        self.assertEqual(raised.exception.code, "embedding_request_failed")
        self.assertEqual(len(models.calls), 1)

        client, models = self.service([ProviderError(429, "RESOURCE_EXHAUSTED")] * 3)
        with self.assertRaises(embedding_service.EmbeddingUpstreamError) as raised:
            embedding_service.generate_chunk_embeddings([chunk(0)], settings=self.settings, client=client, sleep=Mock())
        self.assertEqual(raised.exception.code, "embedding_retries_exhausted")
        self.assertEqual(len(models.calls), 3)

    def test_errors_and_logs_never_expose_source_text_or_credentials(self):
        client, _ = self.service([ProviderError(500, "INTERNAL")])
        self.settings.embedding_max_retries = 0
        with patch.object(embedding_service.logger, "warning") as warning:
            with self.assertRaises(embedding_service.EmbeddingUpstreamError) as raised:
                embedding_service.generate_chunk_embeddings([chunk(0, "private document text")], settings=self.settings, client=client)
        self.assertNotIn("private document text", str(raised.exception))
        self.assertNotIn("not-for-logs", repr(warning.call_args))
        self.assertNotIn("private document text", repr(warning.call_args))


if __name__ == "__main__":
    unittest.main()
