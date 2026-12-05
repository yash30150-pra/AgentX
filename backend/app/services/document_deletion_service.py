"""Owner-scoped, retryable document deletion across DB and private storage."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Document
from app.services.supabase_storage_service import SupabaseStorageError
from app.services.file_validation_service import DOCUMENT_MIMES


class DocumentDeletionError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class DeletionStorage(Protocol):
    def delete_object(self, object_key: str, *, missing_ok: bool = False) -> None: ...


def delete_owned_document(db: Session, document_id: UUID, user_id: UUID, storage: DeletionStorage) -> None:
    """Mark deleting, remove storage, then remove DB row and cascading chunks.

    A storage or final DB failure leaves the row in ``deleting`` so the owner
    can explicitly retry. No storage deletion occurs while processing is active.
    """
    try:
        document = (db.query(Document).filter_by(id=document_id, user_id=user_id)
                    .execution_options(populate_existing=True).with_for_update().one_or_none())
        if document is None:
            db.rollback()
            return
        if document.status == "processing":
            # An expired lease is evidence that this worker no longer owns the
            # document. The locked transition below fences any late writer.
            now = db.scalar(select(func.now()))
            if document.processing_lease_expires_at is None or document.processing_lease_expires_at > now:
                raise DocumentDeletionError("document_processing_conflict", "Document processing is in progress.")
        storage_path = document.storage_path
        allowed = {f"users/{user_id}/documents/{document_id}/source.{extension}" for extension in ('pdf', *DOCUMENT_MIMES)}
        if storage_path not in allowed:
            raise DocumentDeletionError("storage_path_invalid", "The document source cannot be safely deleted.")
        document.status = "deleting"
        document.error_code = None
        document.processing_token = None
        document.processing_lease_expires_at = None
        db.commit()
    except Exception:
        db.rollback()
        raise

    try:
        storage.delete_object(storage_path, missing_ok=True)
    except SupabaseStorageError as exc:
        try:
            db.execute(update(Document).where(Document.id == document_id, Document.user_id == user_id,
                       Document.status == 'deleting').values(error_code='storage_cleanup_failed'))
            db.commit()
        except SQLAlchemyError:
            db.rollback()  # Keep the durable deleting tombstone even if diagnostics fail.
        raise DocumentDeletionError("storage_cleanup_failed", "Document storage cleanup failed; retry deletion.") from exc

    try:
        db.execute(delete(Document).where(Document.id == document_id, Document.user_id == user_id, Document.status == "deleting"))
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise DocumentDeletionError("database_cleanup_failed", "Document cleanup could not be completed; retry deletion.") from exc
