import os
import hashlib
import tempfile
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy.exc import SQLAlchemyError

from app.models import Document, DocumentChunk
from app.services.document_chunking_service import ChunkingConfigurationError, DocumentTextChunk
from app.services.document_processing_service import DocumentProcessingError, process_document
from app.services.embedding_service import ChunkEmbedding, EmbeddingUpstreamError
from app.services.supabase_storage_service import SupabaseStorageError
from app.services.text_extraction_service import ExtractionResult, TextExtractionError


class Query:
    def __init__(self, rows):
        self.rows = rows
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters.update(kwargs)
        return self

    def _matching(self):
        return [row for row in self.rows if all(getattr(row, name) == value for name, value in self.filters.items())]

    def count(self):
        return len(self._matching())

    def delete(self, synchronize_session=False):
        matching = self._matching()
        self.rows[:] = [row for row in self.rows if row not in matching]
        return len(matching)


class FakeSession:
    def __init__(self, document, *, chunks=None, claim_rowcount=1, fail_commit_at=None):
        self.document = document
        self.chunks = chunks or []
        self.claim_rowcount = claim_rowcount
        self.fail_commit_at = fail_commit_at
        self.commit_count = 0
        self.rollback_count = 0
        self.added = []
        self.pending = []

    def get(self, model, identifier):
        return self.document if model is Document and identifier == self.document.id else None

    def execute(self, statement):
        if self.claim_rowcount == 0:
            self.document.status = "processing"
        else:
            values = statement.compile().params
            for name in ("status", "error_code", "processing_token", "processing_lease_expires_at"):
                if name in values:
                    setattr(self.document, name, values[name])
        return SimpleNamespace(rowcount=self.claim_rowcount)

    def query(self, model):
        if model is DocumentChunk:
            return Query(self.chunks)
        if model is Document:
            return DocumentQuery(self.document)
        raise AssertionError(f"Unexpected query model: {model}")

    def add_all(self, rows):
        self.pending.extend(rows)
        self.added.extend(rows)

    def commit(self):
        self.commit_count += 1
        if self.fail_commit_at == self.commit_count:
            raise SQLAlchemyError("database error with private content")
        self.chunks.extend(self.pending)
        self.pending.clear()

    def rollback(self):
        self.rollback_count += 1
        self.pending.clear()

    def expire_all(self):
        return None


class DocumentQuery:
    def __init__(self, document): self.document = document
    def filter(self, *_conditions): return self
    def with_for_update(self): return self
    def one_or_none(self): return self.document


class FakeStorage:
    def __init__(self, *, error=None):
        self.error = error
        self.downloaded_path = None
        self.calls = []

    @contextmanager
    def downloaded_object(self, object_key, *, expected_prefix):
        self.calls.append((object_key, expected_prefix))
        if self.error:
            raise self.error
        project_temp = Path(__file__).parents[2] / ".tmp"
        project_temp.mkdir(exist_ok=True)
        descriptor, name = tempfile.mkstemp(dir=project_temp, suffix=".pdf")
        os.close(descriptor)
        Path(name).write_bytes(b"%PDF-1.7")
        Path(name).chmod(0o600)
        self.downloaded_path = Path(name)
        try:
            yield self.downloaded_path
        finally:
            self.downloaded_path.unlink(missing_ok=True)


class Settings:
    gemini_embedding_model = "gemini-embedding-2"
    gemini_embedding_dimensions = 768


def make_document(*, status="queued", user_id=None):
    document_id = uuid.uuid4()
    user_id = user_id or uuid.uuid4()
    return Document(
        id=document_id,
        user_id=user_id,
        storage_path=f"users/{user_id}/documents/{document_id}/source.pdf",
        original_filename="document.pdf",
        content_type="application/pdf",
        size_bytes=len(b"%PDF-1.7"),
        checksum_sha256=hashlib.sha256(b"%PDF-1.7").hexdigest(),
        status=status,
        metadata_={},
    )


def chunks():
    return [
        DocumentTextChunk(0, "First source text", {"sources": [{"format": "pdf", "page_number": 1}]}, 17),
        DocumentTextChunk(1, "Second source text", {"sources": [{"format": "pdf", "page_number": 2}]}, 18),
    ]


def embeddings(items):
    return [ChunkEmbedding(item.chunk_index, [0.1] * 768, 768, "gemini-embedding-2") for item in items]


class DocumentProcessingTests(unittest.TestCase):
    def run_pipeline(self, db, document, *, storage=None, extractor=None, chunker=None, embedder=None, user_id=None):
        return process_document(
            db,
            document.id,
            user_id or document.user_id,
            storage=storage or FakeStorage(),
            extractor=extractor or (lambda _path, _format: ExtractionResult("text", {"format": "pdf", "pages": []})),
            chunker=chunker or (lambda _extraction: chunks()),
            embedder=embedder or embeddings,
            settings=Settings(),
        )

    def test_successful_processing_persists_ordered_chunks_vectors_and_metadata(self):
        document = make_document()
        db = FakeSession(document)
        storage = FakeStorage()
        events = []
        result = self.run_pipeline(
            db,
            document,
            storage=storage,
            extractor=lambda path, format: events.append(("extract", path.exists(), format)) or ExtractionResult("text", {"format": "pdf", "pages": []}),
            chunker=lambda extraction: events.append(("chunk", extraction.text)) or chunks(),
            embedder=lambda items: events.append(("embed", [item.chunk_index for item in items])) or embeddings(items),
        )
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.chunk_count, 2)
        self.assertEqual(events[0][0], "extract")
        self.assertEqual([item[0] for item in events], ["extract", "chunk", "embed"])
        self.assertEqual(document.status, "ready")
        self.assertIsNone(document.error_code)
        self.assertEqual([item.chunk_index for item in db.chunks], [0, 1])
        self.assertEqual(len(db.chunks[0].embedding), 768)
        self.assertEqual(db.chunks[0].source_metadata["sources"][0]["page_number"], 1)
        self.assertFalse(storage.downloaded_path.exists())

    def test_empty_extraction_extraction_chunking_embedding_and_storage_failures_mark_failed(self):
        # Each failure uses its own document/session so status handling is observable.
        document = make_document(); db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, chunker=lambda _result: [])
        self.assertEqual(raised.exception.code, "no_meaningful_chunks"); self.assertEqual(document.status, "failed")

        document = make_document(); db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, extractor=lambda _path, _format: (_ for _ in ()).throw(TextExtractionError("bad", "safe")))
        self.assertEqual(raised.exception.code, "text_extraction_failed"); self.assertEqual(document.status, "failed")

        document = make_document(); db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, chunker=lambda _result: (_ for _ in ()).throw(ChunkingConfigurationError("bad")))
        self.assertEqual(raised.exception.code, "document_chunking_failed"); self.assertEqual(document.status, "failed")

        document = make_document(); db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, embedder=lambda _items: (_ for _ in ()).throw(EmbeddingUpstreamError("failed", "safe")))
        self.assertEqual(raised.exception.code, "embedding_generation_failed"); self.assertEqual(document.status, "failed")

        document = make_document(); db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, storage=FakeStorage(error=SupabaseStorageError("failed", "provider secret")))
        self.assertEqual(raised.exception.code, "storage_download_failed"); self.assertEqual(document.status, "failed")

    def test_persistence_failure_rolls_back_and_failed_retry_replaces_stale_chunks(self):
        document = make_document()
        db = FakeSession(document, fail_commit_at=2)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document)
        self.assertEqual(raised.exception.code, "chunk_persistence_failed")
        self.assertEqual(document.status, "failed")

        stale = DocumentChunk(document_id=document.id, chunk_index=99, content="stale", content_hash="b" * 64, source_metadata={}, embedding_model="gemini-embedding-2", embedding_dimensions=768, embedding=[0.0] * 768)
        document.status = "failed"
        db = FakeSession(document, chunks=[stale])
        result = self.run_pipeline(db, document)
        self.assertEqual(result.status, "ready")
        self.assertEqual([item.chunk_index for item in db.chunks], [0, 1])

    def test_ready_deleting_concurrent_and_ownership_states_are_safe(self):
        ready = make_document(status="ready")
        existing = DocumentChunk(document_id=ready.id, chunk_index=0, content="done", content_hash="c" * 64, source_metadata={}, embedding_model="gemini-embedding-2", embedding_dimensions=768, embedding=[0.0] * 768)
        result = self.run_pipeline(FakeSession(ready, chunks=[existing]), ready)
        self.assertTrue(result.already_processed)

        deleting = make_document(status="deleting")
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(FakeSession(deleting), deleting)
        self.assertEqual(raised.exception.code, "document_deleting")

        concurrent = make_document()
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(FakeSession(concurrent, claim_rowcount=0), concurrent)
        self.assertEqual(raised.exception.code, "document_processing_conflict")

        owned = make_document()
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(FakeSession(owned), owned, user_id=uuid.uuid4())
        self.assertEqual(raised.exception.code, "document_not_found")

    def test_embedding_alignment_and_storage_path_are_validated_without_duplicate_records(self):
        document = make_document()
        db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, embedder=lambda items: embeddings(items)[:1])
        self.assertEqual(raised.exception.code, "embedding_response_mismatch")
        self.assertEqual(db.chunks, [])

        document = make_document()
        document.storage_path = "users/other/documents/source.pdf"
        db = FakeSession(document)
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document)
        self.assertEqual(raised.exception.code, "storage_path_invalid")
        self.assertEqual(document.status, "failed")

    def test_download_checksum_mismatch_fails_before_extraction(self):
        document = make_document()
        document.checksum_sha256 = "0" * 64
        db = FakeSession(document)
        storage = FakeStorage()
        called = []
        with self.assertRaises(DocumentProcessingError) as raised:
            self.run_pipeline(db, document, storage=storage, extractor=lambda *_args: called.append(True))
        self.assertEqual(raised.exception.code, "document_source_invalid")
        self.assertEqual(called, [])
        self.assertFalse(storage.downloaded_path.exists())


if __name__ == "__main__":
    unittest.main()
