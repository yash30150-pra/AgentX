"""Streaming, content-safe validation for document ingestion uploads."""
from __future__ import annotations

import hashlib
import os
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterator, Protocol


PDF_SIGNATURE = b"%PDF-"
ALLOWED_PDF_MIME_TYPES = frozenset({"application/pdf", "application/x-pdf"})


class UploadReader(Protocol):
    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...


class FileValidationError(ValueError):
    """Safe validation failure suitable for API mapping without file content."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass
class ValidatedUpload:
    temporary_path: Path
    original_filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str

    def cleanup(self) -> None:
        try:
            self.temporary_path.unlink(missing_ok=True)
        except OSError:
            # Cleanup failures must not reveal local paths or file content.
            pass


def safe_display_filename(filename: str | None) -> str:
    """Normalize a client filename for metadata only; never use it as a path."""
    candidate = (filename or "upload.pdf").replace("\x00", "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return candidate or "upload.pdf"


def _validate_pdf_metadata(filename: str | None, content_type: str | None) -> tuple[str, str]:
    safe_filename = safe_display_filename(filename)
    if Path(safe_filename).suffix.lower() != ".pdf":
        raise FileValidationError("unsupported_file_type", "Only PDF uploads are supported at this stage.")
    mime_type = (content_type or "").lower().split(";", 1)[0].strip()
    if mime_type not in ALLOWED_PDF_MIME_TYPES:
        raise FileValidationError("invalid_content_type", "The uploaded file must declare a PDF content type.")
    return safe_filename, mime_type


async def stream_validate_pdf_upload(
    upload: UploadReader,
    *,
    max_bytes: int,
    chunk_bytes: int,
) -> ValidatedUpload:
    """Write and validate a PDF incrementally without loading it into memory."""
    filename, content_type = _validate_pdf_metadata(upload.filename, upload.content_type)
    digest = hashlib.sha256()
    total_bytes = 0
    header = bytearray()
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(prefix="edith-upload-", suffix=".pdf", delete=False) as temporary_file:
            temporary_path = Path(temporary_file.name)
            try:
                os.chmod(temporary_path, 0o600)
            except OSError:
                # The platform may not support POSIX-style modes; the temporary
                # file is still uniquely named and never exposed to clients.
                pass

            while True:
                block = await upload.read(chunk_bytes)
                if not block:
                    break
                total_bytes += len(block)
                if total_bytes > max_bytes:
                    raise FileValidationError("file_too_large", "The uploaded file exceeds the maximum allowed size.")
                if len(header) < len(PDF_SIGNATURE):
                    header.extend(block[: len(PDF_SIGNATURE) - len(header)])
                digest.update(block)
                temporary_file.write(block)

        if not bytes(header).startswith(PDF_SIGNATURE):
            raise FileValidationError("invalid_file_signature", "The uploaded file is not a valid PDF document.")

        return ValidatedUpload(
            temporary_path=temporary_path,
            original_filename=filename,
            content_type=content_type,
            size_bytes=total_bytes,
            checksum_sha256=digest.hexdigest(),
        )
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


@asynccontextmanager
async def validated_pdf_upload(
    upload: UploadReader,
    *,
    max_bytes: int,
    chunk_bytes: int,
) -> AsyncIterator[ValidatedUpload]:
    """Yield a validated temporary PDF and delete it when ingestion completes."""
    result = await stream_validate_pdf_upload(upload, max_bytes=max_bytes, chunk_bytes=chunk_bytes)
    try:
        yield result
    finally:
        result.cleanup()
