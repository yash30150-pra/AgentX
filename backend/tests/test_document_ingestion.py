import hashlib
import unittest
import uuid
from types import SimpleNamespace
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.models import Document, User
from app.services.document_ingestion_service import (
    DocumentIngestionError,
    DuplicateDocumentError,
    get_document_for_user,
    ingest_pdf_upload,
    list_documents_for_user,
)
from app.services.file_validation_service import FileValidationError
from app.services.supabase_storage_service import SupabaseStorageError


class FakeUpload:
    def __init__(self, filename="report.pdf", content_type="application/pdf", content=b"%PDF-1.7\ncontent"):
        self.filename, self.content_type, self.content = filename, content_type, content
        self.offset = 0

    async def read(self, size=-1):
        if self.offset >= len(self.content): return b""
        end = len(self.content) if size < 0 else self.offset + size
        value = self.content[self.offset:end]; self.offset += len(value); return value


def run(coroutine):
    try: coroutine.send(None)
    except StopIteration as result: return result.value
    raise AssertionError("Test fake upload unexpectedly awaited external I/O")


class Query:
    def __init__(self, documents): self.documents=documents; self.filters={}; self._offset=0; self._limit=None
    def filter_by(self, **kwargs): self.filters.update(kwargs); return self
    def order_by(self, *_): return self
    def offset(self, value): self._offset=value; return self
    def limit(self, value): self._limit=value; return self
    def _filtered(self): return [x for x in self.documents if all(getattr(x,k)==v for k,v in self.filters.items())]
    def first(self): return next(iter(self._filtered()), None)
    def one_or_none(self): return self.first()
    def all(self):
        rows=sorted(self._filtered(), key=lambda x: (str(x.created_at),str(x.id)), reverse=True)
        return rows[self._offset:self._offset+self._limit if self._limit is not None else None]


class FakeSession:
    def __init__(self, user, documents=None, fail_commit=False):
        self.user=user; self.documents=documents or []; self.new=set(); self.dirty=set(); self.deleted=set(); self.fail_commit=fail_commit; self.rolled_back=False
    def get(self, model, identifier): return self.user if model is User and identifier == self.user.id else None
    def get_bind(self): return SimpleNamespace(dialect=SimpleNamespace(name='sqlite'))
    def query(self, model): return Query(self.documents)
    def add(self, item): self.documents.append(item); self.new.add(item)
    def commit(self):
        if self.fail_commit: raise SQLAlchemyError("database error with secret")
        self.new.clear()
    def refresh(self, item): return item
    def rollback(self): self.rolled_back=True; self.new.clear()


class FakeStorage:
    def __init__(self, upload_error=None): self.uploaded=[]; self.deleted=[]; self.upload_error=upload_error
    def upload_file(self, temporary_path, object_key, content_type):
        self.uploaded.append((temporary_path,object_key,content_type))
        if self.upload_error: raise self.upload_error
    def delete_object(self, object_key): self.deleted.append(object_key)


class Settings:
    document_max_upload_bytes=1024
    document_upload_chunk_bytes=32


class DocumentIngestionTests(unittest.TestCase):
    def setUp(self): self.user=User(id=uuid.uuid4(),name="Owner",email="owner@example.test")

    def test_successful_upload_persists_queued_document_and_cleans_temp_file(self):
        db=FakeSession(self.user); storage=FakeStorage()
        document=run(ingest_pdf_upload(db,FakeUpload(),self.user.id,storage=storage,settings=Settings()))
        self.assertEqual(document.status,"queued"); self.assertEqual(document.user_id,self.user.id)
        self.assertEqual(len(db.documents),1); self.assertEqual(len(storage.uploaded),1)
        temp_path,key,_=storage.uploaded[0]
        self.assertFalse(Path(temp_path).exists())
        self.assertEqual(key,f"users/{self.user.id}/documents/{document.id}/source.pdf")

    def test_invalid_user_has_no_storage_side_effect(self):
        db=FakeSession(self.user); storage=FakeStorage()
        with self.assertRaisesRegex(DocumentIngestionError,"User not found") as raised:
            run(ingest_pdf_upload(db,FakeUpload(),uuid.uuid4(),storage=storage,settings=Settings()))
        self.assertEqual(raised.exception.code,"user_not_found"); self.assertEqual(storage.uploaded,[])

    def test_duplicate_prevents_second_storage_upload(self):
        checksum=hashlib.sha256(b"%PDF-1.7\ncontent").hexdigest()
        existing=Document(id=uuid.uuid4(),user_id=self.user.id,storage_path="users/a/documents/b/source.pdf",original_filename="old.pdf",content_type="application/pdf",size_bytes=1,checksum_sha256=checksum,status="queued",metadata_={})
        db=FakeSession(self.user,[existing]); storage=FakeStorage()
        with self.assertRaises(DuplicateDocumentError) as raised:
            run(ingest_pdf_upload(db,FakeUpload(),self.user.id,storage=storage,settings=Settings()))
        self.assertEqual(raised.exception.document_id,existing.id); self.assertEqual(storage.uploaded,[])

    def test_validation_failures_do_not_upload_or_persist(self):
        db=FakeSession(self.user); storage=FakeStorage()
        with self.assertRaises(FileValidationError):
            run(ingest_pdf_upload(db,FakeUpload(filename="bad.txt"),self.user.id,storage=storage,settings=Settings()))
        with self.assertRaises(FileValidationError):
            run(ingest_pdf_upload(db,FakeUpload(content=b"invalid"),self.user.id,storage=storage,settings=Settings()))
        with self.assertRaises(FileValidationError):
            run(ingest_pdf_upload(db,FakeUpload(content=b"%PDF-" + b"x"*2000),self.user.id,storage=storage,settings=Settings()))
        self.assertEqual(storage.uploaded,[]); self.assertEqual(db.documents,[])

    def test_storage_failure_rolls_back_without_document(self):
        db=FakeSession(self.user); storage=FakeStorage(SupabaseStorageError("storage_timeout","safe"))
        with self.assertRaises(SupabaseStorageError): run(ingest_pdf_upload(db,FakeUpload(),self.user.id,storage=storage,settings=Settings()))
        self.assertTrue(db.rolled_back); self.assertEqual(db.documents,[])

    def test_commit_failure_compensates_with_storage_delete(self):
        db=FakeSession(self.user,fail_commit=True); storage=FakeStorage()
        with self.assertRaisesRegex(DocumentIngestionError,"metadata could not be saved") as raised:
            run(ingest_pdf_upload(db,FakeUpload(),self.user.id,storage=storage,settings=Settings()))
        self.assertEqual(raised.exception.code,"document_persistence_failed")
        self.assertTrue(db.rolled_back); self.assertEqual(len(storage.deleted),1)
        self.assertEqual(storage.deleted[0],storage.uploaded[0][1])

    def test_refresh_failure_after_commit_does_not_delete_committed_source(self):
        db=FakeSession(self.user); storage=FakeStorage()
        def fail_refresh(_item): raise SQLAlchemyError("refresh failed")
        db.refresh=fail_refresh
        with self.assertRaises(SQLAlchemyError):
            run(ingest_pdf_upload(db,FakeUpload(),self.user.id,storage=storage,settings=Settings()))
        self.assertEqual(len(db.documents),1)
        self.assertEqual(storage.deleted,[])

    def test_owner_scoped_retrieval_and_pagination(self):
        other=uuid.uuid4()
        docs=[Document(id=uuid.uuid4(),user_id=self.user.id,storage_path=f"u/{n}",original_filename=f"{n}.pdf",content_type="application/pdf",size_bytes=1,checksum_sha256=str(n)*64,status="queued",metadata_={}) for n in range(3)]
        docs.append(Document(id=uuid.uuid4(),user_id=other,storage_path="other",original_filename="other.pdf",content_type="application/pdf",size_bytes=1,checksum_sha256="z"*64,status="queued",metadata_={}))
        db=FakeSession(self.user,docs)
        self.assertIs(get_document_for_user(db,docs[0].id,self.user.id),docs[0])
        self.assertIsNone(get_document_for_user(db,docs[0].id,other))
        self.assertEqual(len(list_documents_for_user(db,self.user.id,limit=2,offset=0)),2)


if __name__ == "__main__": unittest.main()
