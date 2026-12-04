import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app.api.routes import documents
from app.models import Document
from app.services.document_ingestion_service import DocumentIngestionError, DuplicateDocumentError
from app.services.document_processing_service import DocumentProcessingError, DocumentProcessingResult
from app.services.file_validation_service import FileValidationError
from app.services.supabase_storage_service import SupabaseStorageError


def run_immediate(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as completed:
        return completed.value
    raise AssertionError("The mocked API coroutine unexpectedly awaited external I/O")


class DocumentsApiTests(unittest.TestCase):
    def setUp(self):
        self.user_id=uuid.uuid4()
        self.user=SimpleNamespace(id=self.user_id)
        self.document=Document(id=uuid.uuid4(),user_id=self.user_id,storage_path="private",original_filename="safe.pdf",content_type="application/pdf",size_bytes=12,checksum_sha256="a"*64,status="queued",metadata_={})

    def test_upload_success_and_safe_error_mapping(self):
        with patch.object(documents,"ingest_pdf_upload",new=AsyncMock(return_value=self.document)):
            result=run_immediate(documents.upload_document(self.user_id,SimpleNamespace(),SimpleNamespace(),self.user))
        self.assertIs(result,self.document)
        with patch.object(documents,"ingest_pdf_upload",new=AsyncMock(side_effect=DuplicateDocumentError(self.document.id))):
            with self.assertRaises(HTTPException) as raised: run_immediate(documents.upload_document(self.user_id,SimpleNamespace(),SimpleNamespace(),self.user))
        self.assertEqual(raised.exception.status_code,409)
        self.assertNotIn("private",raised.exception.detail)

    def test_upload_maps_validation_storage_and_user_errors_safely(self):
        cases=[(FileValidationError("unsupported_file_type","Only PDF uploads are supported at this stage."),415),(SupabaseStorageError("storage_http_failed","provider secret"),502),(DocumentIngestionError("user_not_found","User not found."),404)]
        for error,code in cases:
            with self.subTest(error=type(error).__name__), patch.object(documents,"ingest_pdf_upload",new=AsyncMock(side_effect=error)):
                with self.assertRaises(HTTPException) as raised: run_immediate(documents.upload_document(self.user_id,SimpleNamespace(),SimpleNamespace(),self.user))
            self.assertEqual(raised.exception.status_code,code)
            self.assertNotIn("provider secret",raised.exception.detail)

    def test_retrieval_list_and_ownership_isolation(self):
        with patch.object(documents,"get_document_for_user",return_value=self.document):
            self.assertIs(documents.get_document(self.document.id,self.user_id,SimpleNamespace(),self.user),self.document)
        with patch.object(documents,"get_document_for_user",return_value=None):
            with self.assertRaises(HTTPException) as raised: documents.get_document(self.document.id,uuid.uuid4(),SimpleNamespace(),self.user)
        self.assertEqual(raised.exception.status_code,404)
        with patch.object(documents,"list_documents_for_user",return_value=[self.document]) as listing:
            result=documents.list_documents(self.user_id,1,0,SimpleNamespace(),self.user)
        self.assertEqual(result,[self.document]); listing.assert_called_once()

    def test_process_endpoint_maps_success_states_and_safe_errors(self):
        processed = DocumentProcessingResult(self.document.id, "ready", 2, "gemini-embedding-2", 768)
        with patch.object(documents, "process_document", return_value=processed):
            result = documents.process_uploaded_document(self.document.id, self.user_id, SimpleNamespace(), self.user)
        self.assertEqual(result.status, "ready")
        self.assertEqual(result.chunk_count, 2)

        ready = DocumentProcessingResult(self.document.id, "ready", 2, "gemini-embedding-2", 768, already_processed=True)
        with patch.object(documents, "process_document", return_value=ready):
            result = documents.process_uploaded_document(self.document.id, self.user_id, SimpleNamespace(), self.user)
        self.assertTrue(result.already_processed)

        cases = [
            (DocumentProcessingError("document_not_found", "Document not found."), 404),
            (DocumentProcessingError("document_processing_conflict", "Processing is already in progress."), 409),
            (DocumentProcessingError("embedding_generation_failed", "private provider response"), 502),
        ]
        for error, code in cases:
            with self.subTest(code=code), patch.object(documents, "process_document", side_effect=error):
                with self.assertRaises(HTTPException) as raised:
                    documents.process_uploaded_document(self.document.id, self.user_id, SimpleNamespace(), self.user)
            self.assertEqual(raised.exception.status_code, code)
            self.assertNotIn("private provider response", raised.exception.detail)


if __name__ == "__main__": unittest.main()
