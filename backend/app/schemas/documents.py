from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    """Safe document metadata; object keys and checksums remain server-side."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    error_code: str | None
    processing_lease_expires_at: datetime | None = None
    processing_next_retry_at: datetime | None = None
    processing_retryable: bool | None = None
    created_at: datetime
    updated_at: datetime


class DocumentUploadResponse(DocumentResponse):
    pass


class ChunkSource(BaseModel):
    content: str


class DocumentProcessingResponse(BaseModel):
    document_id: UUID
    status: str
    chunk_count: int
    embedding_model: str | None
    embedding_dimensions: int | None
    already_processed: bool = False
