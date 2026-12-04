from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db_session
from app.core.authentication import get_current_user
from app.core.config import get_settings
from app.models import Document, DocumentChunk
from app.schemas.documents import ChunkSource
from app.schemas.documents import DocumentProcessingResponse, DocumentResponse, DocumentUploadResponse
from app.services.document_ingestion_service import (
    DocumentIngestionError,
    DuplicateDocumentError,
    get_document_for_user,
    ingest_pdf_upload,
    list_documents_for_user,
)
from app.services.file_validation_service import FileValidationError
from app.services.document_processing_service import DocumentProcessingError, process_document
from app.services.document_deletion_service import DocumentDeletionError, delete_owned_document
from app.services.supabase_storage_service import SupabaseStorageConfigurationError, SupabaseStorageError, SupabaseStorageService

router = APIRouter(prefix="/documents", tags=["documents"])


def _validation_status(error: FileValidationError) -> int:
    if error.code == "file_too_large":
        return status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    if error.code == "unsupported_file_type":
        return status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    return status.HTTP_400_BAD_REQUEST


def _processing_detail(code: str) -> str:
    return {
        "document_not_found": "Document not found.",
        "document_processing_conflict": "Document processing is already in progress.",
        "document_deleting": "Document is being deleted and cannot be processed.",
        "document_claim_lost": "The processing claim has expired or is no longer valid.",
        "document_retry_limit": "Document processing retry limit reached.",
        "document_retry_permanent": "This document cannot be retried automatically.",
        "document_retry_wait": "Document processing retry is not yet available.",
        "text_extraction_failed": "Document text could not be extracted.",
        "no_meaningful_chunks": "The document has no extractable text to process.",
        "stored_format_unsupported": "The stored document format is not supported.",
        "document_source_invalid": "The stored document failed integrity validation.",
        "storage_download_failed": "Document storage is unavailable.",
        "embedding_generation_failed": "Document embeddings could not be generated.",
    }.get(code, "Document processing failed.")


@router.post("", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    user_id: UUID | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
    user = Depends(get_current_user),
) -> Document:
    """Development-only ownership uses client-supplied user_id; authentication is not yet implemented."""
    try:
        if user_id is not None and user_id != user.id:
            raise HTTPException(status_code=404, detail="User not found")
        return await ingest_pdf_upload(db, file, user.id)
    except FileValidationError as exc:
        raise HTTPException(status_code=_validation_status(exc), detail=str(exc)) from exc
    except DuplicateDocumentError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DocumentIngestionError as exc:
        code = status.HTTP_404_NOT_FOUND if exc.code == "user_not_found" else status.HTTP_500_INTERNAL_SERVER_ERROR
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except SupabaseStorageConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Document storage is not configured.") from exc
    except SupabaseStorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document storage operation failed.") from exc


@router.post("/{document_id}/process", response_model=DocumentProcessingResponse)
def process_uploaded_document(
    document_id: UUID,
    user_id: UUID | None = Query(None),
    db: Session = Depends(get_db_session),
    user = Depends(get_current_user),
) -> DocumentProcessingResponse:
    """Synchronously process a document; client user_id remains development-only."""
    try:
        if user_id is not None and user_id != user.id:
            raise HTTPException(status_code=404, detail="Document not found")
        result = process_document(db, document_id, user.id)
        return DocumentProcessingResponse(
            document_id=result.document_id,
            status=result.status,
            chunk_count=result.chunk_count,
            embedding_model=result.embedding_model,
            embedding_dimensions=result.embedding_dimensions,
            already_processed=result.already_processed,
        )
    except DocumentProcessingError as exc:
        if exc.code == "document_not_found":
            http_status = status.HTTP_404_NOT_FOUND
        elif exc.code in {"document_processing_conflict", "document_deleting", "document_claim_lost", "document_retry_limit", "document_retry_permanent", "document_retry_wait"}:
            http_status = status.HTTP_409_CONFLICT
        elif exc.code in {"text_extraction_failed", "no_meaningful_chunks", "stored_format_unsupported", "document_source_invalid"}:
            http_status = status.HTTP_422_UNPROCESSABLE_ENTITY
        elif exc.code in {"storage_download_failed", "embedding_generation_failed"}:
            http_status = status.HTTP_502_BAD_GATEWAY
        else:
            http_status = status.HTTP_500_INTERNAL_SERVER_ERROR
        raise HTTPException(status_code=http_status, detail=_processing_detail(exc.code)) from exc
    except SupabaseStorageConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Document storage is not configured.") from exc


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    user_id: UUID | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db_session),
    user = Depends(get_current_user),
) -> list[Document]:
    """Development-only ownership check; replace client user_id with auth identity later."""
    if user_id is not None and user_id != user.id:
        raise HTTPException(status_code=404, detail="User not found")
    return list_documents_for_user(db, user.id, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: UUID, user_id: UUID | None = Query(None), db: Session = Depends(get_db_session), user = Depends(get_current_user)) -> Document:
    """Return a document only when its id and development-only owner match."""
    document = get_document_for_user(db, document_id, user.id) if user_id is None or user_id == user.id else None
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


@router.get("/{document_id}/chunks/{chunk_index}", response_model=ChunkSource)
def read_chunk_source(document_id: UUID, chunk_index: int, response: Response,
                      db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    content = (db.query(DocumentChunk.content)
               .join(Document, Document.id == DocumentChunk.document_id)
               .filter(Document.id == document_id, Document.user_id == user.id,
                       Document.status == "ready", DocumentChunk.chunk_index == chunk_index)
               .scalar())
    if content is None:
        raise HTTPException(404, "Document source not found")
    response.headers["Cache-Control"] = "private, no-store"
    return ChunkSource(content=content)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: UUID, db: Session = Depends(get_db_session), user = Depends(get_current_user)) -> Response:
    """Delete owned data when explicitly enabled after deployment review."""
    settings = get_settings()
    if not settings.document_deletion_enabled:
        raise HTTPException(status_code=503, detail="Document deletion is not enabled.")
    try:
        storage = SupabaseStorageService.from_settings(settings)
        delete_owned_document(db, document_id, user.id, storage)
    except SupabaseStorageConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Document storage is not configured.") from exc
    except DocumentDeletionError as exc:
        if exc.code == "document_processing_conflict":
            code = 409
        elif exc.code == "storage_cleanup_failed":
            code = 502
        else:
            code = 500
        raise HTTPException(status_code=code, detail="Document deletion could not be completed.") from exc
    return Response(status_code=204)
