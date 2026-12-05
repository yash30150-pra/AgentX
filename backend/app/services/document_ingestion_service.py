"""Document upload orchestration with database/storage compensation."""
from __future__ import annotations

import logging
import hashlib
import uuid
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Document, User
from app.services.file_validation_service import UploadReader, validated_document_upload
from app.services.supabase_storage_service import SupabaseStorageError, SupabaseStorageService

logger = logging.getLogger(__name__)


class DocumentIngestionError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class DuplicateDocumentError(DocumentIngestionError):
    def __init__(self, document_id: uuid.UUID):
        self.document_id = document_id
        super().__init__("duplicate_document", "An identical document already exists for this user.")


class StorageOperations(Protocol):
    def upload_file(self, temporary_path, object_key: str, content_type: str) -> None: ...
    def delete_object(self, object_key: str) -> None: ...


def _ensure_clean_session(db: Session) -> None:
    if getattr(db, "new", ()) or getattr(db, "dirty", ()) or getattr(db, "deleted", ()):
        raise DocumentIngestionError("database_session_busy", "The document upload session is not ready.")


async def ingest_pdf_upload(
    db: Session,
    upload: UploadReader,
    user_id: uuid.UUID,
    *,
    storage: StorageOperations | None = None,
    settings: Settings | None = None,
) -> Document:
    """Validate, store and persist a supported document with compensating cleanup."""
    settings = settings or get_settings()
    _ensure_clean_session(db)
    if db.get(User, user_id) is None:
        raise DocumentIngestionError("user_not_found", "User not found.")

    async with validated_document_upload(
        upload,
        max_bytes=settings.document_max_upload_bytes,
        chunk_bytes=settings.document_upload_chunk_bytes,
    ) as validated:
        # Serialize identical owner/checksum uploads across browser sessions.
        # The existing commit/rollback releases this transaction-scoped lock.
        if db.get_bind().dialect.name == 'postgresql':
            lock_key = int.from_bytes(hashlib.sha256(f'document:{user_id}:{validated.checksum_sha256}'.encode()).digest()[:8], signed=True)
            db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key':lock_key})
        existing = db.query(Document).filter_by(user_id=user_id, checksum_sha256=validated.checksum_sha256).first()
        if existing is not None:
            duplicate_id = existing.id
            db.rollback()
            raise DuplicateDocumentError(duplicate_id)

        document_id = uuid.uuid4()
        extension = validated.temporary_path.suffix
        object_key = f"users/{user_id}/documents/{document_id}/source{extension}"
        storage_service = storage or SupabaseStorageService.from_settings(settings)

        try:
            storage_service.upload_file(validated.temporary_path, object_key, validated.content_type)
        except SupabaseStorageError:
            db.rollback()
            raise

        document = Document(
            id=document_id,
            user_id=user_id,
            storage_path=object_key,
            original_filename=validated.original_filename,
            content_type=validated.content_type,
            size_bytes=validated.size_bytes,
            checksum_sha256=validated.checksum_sha256,
            status="queued",
            metadata_={},
        )
        try:
            db.add(document)
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            try:
                storage_service.delete_object(object_key)
            except SupabaseStorageError as cleanup_exc:
                logger.warning(
                    "document_storage_compensation_failed",
                    extra={"document_compensation": {"operation": "delete", "error_type": type(cleanup_exc).__name__}},
                )
            raise DocumentIngestionError("document_persistence_failed", "Document metadata could not be saved.") from exc
        # Once commit succeeds the object is referenced by a durable row.
        # A later refresh error must never trigger storage compensation.
        db.refresh(document)
        return document


def get_document_for_user(db: Session, document_id: uuid.UUID, user_id: uuid.UUID) -> Document | None:
    return db.query(Document).filter_by(id=document_id, user_id=user_id).one_or_none()


def list_documents_for_user(db: Session, user_id: uuid.UUID, *, limit: int, offset: int) -> list[Document]:
    return (
        db.query(Document)
        .filter_by(user_id=user_id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
