import importlib.util
import inspect
import unittest
import uuid
from pathlib import Path

from app.models import Document, DocumentChunk, User


class RagFoundationTests(unittest.TestCase):
    def test_document_and_chunk_models_create_with_relationships(self):
        user = User(id=uuid.uuid4(), name="RAG User", email="rag.user@example.test")
        document = Document(
            user=user,
            storage_path="documents/example.txt",
            original_filename="example.txt",
            content_type="text/plain",
            size_bytes=12,
            checksum_sha256="a" * 64,
            status="queued",
            metadata_={"source": "test"},
        )
        chunk = DocumentChunk(
            document=document,
            chunk_index=0,
            content="Example content",
            content_hash="b" * 64,
            source_metadata={"page": 1},
            embedding_model="gemini-embedding-2",
            embedding_dimensions=768,
            embedding=[0.0] * 768,
        )
        self.assertIs(document.user, user)
        self.assertIn(document, user.documents)
        self.assertIs(chunk.document, document)
        self.assertIn(chunk, document.chunks)

    def test_chunk_foreign_key_cascades_and_unique_constraint_exist(self):
        foreign_keys = list(DocumentChunk.__table__.foreign_keys)
        self.assertEqual(foreign_keys[0].ondelete, "CASCADE")
        constraint_columns = {
            tuple(constraint.columns.keys())
            for constraint in DocumentChunk.__table__.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        }
        self.assertIn(("document_id", "chunk_index"), constraint_columns)

    def test_vector_has_required_dimension_and_database_contract(self):
        vector_type = DocumentChunk.__table__.c.embedding.type
        self.assertEqual(vector_type.dim, 768)
        checks = {constraint.name: str(constraint.sqltext) for constraint in DocumentChunk.__table__.constraints if constraint.__class__.__name__ == "CheckConstraint"}
        self.assertEqual(checks["ck_document_chunks_embedding_dimensions"], "embedding_dimensions = 768")

    def test_models_are_exported(self):
        from app.models import Base, Document as ExportedDocument, DocumentChunk as ExportedChunk
        self.assertIn("documents", Base.metadata.tables)
        self.assertIn("document_chunks", Base.metadata.tables)
        self.assertIs(ExportedDocument, Document)
        self.assertIs(ExportedChunk, DocumentChunk)

    def test_migration_has_forward_and_scoped_downgrade_structure(self):
        migration_path = Path(__file__).parents[1] / "alembic" / "versions" / "20261111_01_rag_document_foundation.py"
        spec = importlib.util.spec_from_file_location("rag_migration", migration_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        source = inspect.getsource(module)
        self.assertEqual(module.revision, "20261111_01")
        self.assertEqual(module.down_revision, "20261109_01")
        self.assertIn("SET LOCAL search_path TO public, extensions", source)
        self.assertIn("Vector(768)", source)
        self.assertIn("ck_document_chunks_embedding_dimensions", source)
        self.assertIn("postgresql_using=\"hnsw\"", source)
        self.assertNotIn("ix_document_chunks_document_index", source)
        self.assertIn('op.drop_table("document_chunks")', source)
        self.assertIn('op.drop_table("documents")', source)
        self.assertNotIn("DROP EXTENSION", source)


if __name__ == "__main__":
    unittest.main()
