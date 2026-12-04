"""Backend-only, private Supabase Storage operations for document ingestion."""
from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlparse

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

STORAGE_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=30.0, pool=5.0)


class StorageHttpClient(Protocol):
    def put(self, url: str, *, content: object, headers: dict[str, str]) -> httpx.Response: ...
    def delete(self, url: str, *, headers: dict[str, str]) -> httpx.Response: ...
    def stream(self, method: str, url: str, *, headers: dict[str, str]) -> AbstractContextManager[httpx.Response]: ...


class SupabaseStorageConfigurationError(RuntimeError):
    pass


class SupabaseStorageError(RuntimeError):
    """Safe error for callers; provider response details stay private."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


ClientFactory = Callable[[], AbstractContextManager[StorageHttpClient]]


class SupabaseStorageService:
    def __init__(self, *, supabase_url: str, bucket: str, service_role_key: str, client_factory: ClientFactory | None = None, max_download_bytes: int = 10 * 1024 * 1024):
        parsed = urlparse(supabase_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise SupabaseStorageConfigurationError("SUPABASE_URL must be an HTTPS URL.")
        if not bucket or "/" in bucket or "\\" in bucket:
            raise SupabaseStorageConfigurationError("SUPABASE_STORAGE_BUCKET is invalid.")
        if not service_role_key:
            raise SupabaseStorageConfigurationError("SUPABASE_SERVICE_ROLE_KEY is not configured.")
        if max_download_bytes < 1:
            raise SupabaseStorageConfigurationError("Document download limit must be positive.")
        self._base_url = supabase_url.rstrip("/")
        self._bucket = bucket
        self._service_role_key = service_role_key
        self._client_factory = client_factory or self._default_client_factory
        self._max_download_bytes = max_download_bytes

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "SupabaseStorageService":
        settings = settings or get_settings()
        if not settings.supabase_url:
            raise SupabaseStorageConfigurationError("SUPABASE_URL is not configured.")
        if not settings.supabase_storage_bucket:
            raise SupabaseStorageConfigurationError("SUPABASE_STORAGE_BUCKET is not configured.")
        if not settings.supabase_service_role_key:
            raise SupabaseStorageConfigurationError("SUPABASE_SERVICE_ROLE_KEY is not configured.")
        return cls(
            supabase_url=settings.supabase_url,
            bucket=settings.supabase_storage_bucket,
            service_role_key=settings.supabase_service_role_key,
            max_download_bytes=settings.document_max_download_bytes,
        )

    @staticmethod
    def _default_client_factory() -> AbstractContextManager[StorageHttpClient]:
        return httpx.Client(timeout=STORAGE_TIMEOUT, follow_redirects=False)

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._service_role_key}",
            "apikey": self._service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _object_url(self, object_key: str) -> str:
        if not object_key or object_key.startswith(("/", "\\")) or "://" in object_key:
            raise SupabaseStorageError("invalid_object_key", "The storage object key is invalid.")
        parts = object_key.replace("\\", "/").split("/")
        if any(not part or part in {".", ".."} for part in parts):
            raise SupabaseStorageError("invalid_object_key", "The storage object key is invalid.")
        return f"{self._base_url}/storage/v1/object/{quote(self._bucket, safe='')}/{quote(object_key, safe='/')}"

    @staticmethod
    def _validate_expected_prefix(object_key: str, expected_prefix: str) -> None:
        if not expected_prefix or not object_key.startswith(expected_prefix):
            raise SupabaseStorageError("storage_object_not_owned", "The storage object key is invalid for this document.")

    @staticmethod
    def _cleanup_download(temporary_path: Path | None) -> None:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

    def upload_file(self, temporary_path: Path, object_key: str, content_type: str) -> None:
        if not temporary_path.is_file():
            raise SupabaseStorageError("storage_source_missing", "The validated upload is no longer available.")
        url = self._object_url(object_key)
        try:
            with temporary_path.open("rb") as source_file, self._client_factory() as client:
                response = client.put(url, content=source_file, headers=self._headers(content_type))
            self._check_response(response, "upload")
        except httpx.TimeoutException as exc:
            self._log_failure("upload", "timeout")
            raise SupabaseStorageError("storage_timeout", "Document storage timed out.") from exc
        except httpx.RequestError as exc:
            self._log_failure("upload", type(exc).__name__)
            raise SupabaseStorageError("storage_request_failed", "Document storage is unavailable.") from exc

    def delete_object(self, object_key: str, *, missing_ok: bool = False) -> None:
        url = self._object_url(object_key)
        try:
            with self._client_factory() as client:
                response = client.delete(url, headers=self._headers())
            if missing_ok and response.status_code == 404:
                return
            self._check_response(response, "delete")
        except httpx.TimeoutException as exc:
            self._log_failure("delete", "timeout")
            raise SupabaseStorageError("storage_timeout", "Document storage timed out.") from exc
        except httpx.RequestError as exc:
            self._log_failure("delete", type(exc).__name__)
            raise SupabaseStorageError("storage_request_failed", "Document storage is unavailable.") from exc

    def download_object(self, object_key: str, *, expected_prefix: str) -> Path:
        """Stream a private object into a secure generated temporary file."""
        self._validate_expected_prefix(object_key, expected_prefix)
        url = self._object_url(object_key)
        temporary_path: Path | None = None
        try:
            suffix = Path(object_key).suffix or ".bin"
            with tempfile.NamedTemporaryFile(prefix="edith-download-", suffix=suffix, delete=False) as temporary_file:
                temporary_path = Path(temporary_file.name)
                try:
                    os.chmod(temporary_path, 0o600)
                except OSError:
                    pass
                with self._client_factory() as client, client.stream("GET", url, headers=self._headers()) as response:
                    self._check_response(response, "download")
                    downloaded_bytes = 0
                    for block in response.iter_bytes(chunk_size=64 * 1024):
                        if block:
                            downloaded_bytes += len(block)
                            if downloaded_bytes > self._max_download_bytes:
                                raise SupabaseStorageError("storage_download_too_large", "The stored document exceeds the download size limit.")
                            temporary_file.write(block)
            return temporary_path
        except httpx.TimeoutException as exc:
            self._cleanup_download(temporary_path)
            self._log_failure("download", "timeout")
            raise SupabaseStorageError("storage_timeout", "Document storage timed out.") from exc
        except httpx.RequestError as exc:
            self._cleanup_download(temporary_path)
            self._log_failure("download", type(exc).__name__)
            raise SupabaseStorageError("storage_request_failed", "Document storage is unavailable.") from exc
        except Exception:
            self._cleanup_download(temporary_path)
            raise

    @contextmanager
    def downloaded_object(self, object_key: str, *, expected_prefix: str):
        """Yield a private object temp file and remove it on every path."""
        temporary_path = self.download_object(object_key, expected_prefix=expected_prefix)
        try:
            yield temporary_path
        finally:
            self._cleanup_download(temporary_path)

    def _check_response(self, response: httpx.Response, operation: str) -> None:
        if response.is_success:
            return
        self._log_failure(operation, "http_error", status_code=response.status_code)
        raise SupabaseStorageError("storage_http_failed", "Document storage rejected the operation.")

    @staticmethod
    def _log_failure(operation: str, reason: str, *, status_code: int | None = None) -> None:
        logger.warning(
            "supabase_storage_failure",
            extra={"storage_failure": {"operation": operation, "reason": reason, "status_code": status_code}},
        )
