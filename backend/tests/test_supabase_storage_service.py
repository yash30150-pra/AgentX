import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.services.supabase_storage_service import (
    SupabaseStorageConfigurationError,
    SupabaseStorageError,
    SupabaseStorageService,
)


class FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300


class FakeDownloadResponse(FakeResponse):
    def __init__(self, status_code: int, blocks=()):
        super().__init__(status_code)
        self.blocks = list(blocks)

    def iter_bytes(self, chunk_size):
        yield from self.blocks


class StreamContext:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def __enter__(self):
        if self.error:
            raise self.error
        return self.response

    def __exit__(self, *_):
        return False


class FakeClient:
    def __init__(self, *, upload_response=None, delete_response=None, download_response=None, upload_error=None, delete_error=None, download_error=None):
        self.upload_response = upload_response or FakeResponse(200)
        self.delete_response = delete_response or FakeResponse(200)
        self.upload_error = upload_error
        self.delete_error = delete_error
        self.download_response = download_response or FakeDownloadResponse(200, [b"%PDF-", b"content"])
        self.download_error = download_error
        self.upload_content = None
        self.headers = []

    def __enter__(self): return self
    def __exit__(self, *_): return False

    def put(self, url, *, content, headers):
        self.upload_content = content
        self.headers.append(headers)
        if self.upload_error: raise self.upload_error
        return self.upload_response

    def delete(self, url, *, headers):
        self.headers.append(headers)
        if self.delete_error: raise self.delete_error
        return self.delete_response

    def stream(self, method, url, *, headers):
        self.headers.append(headers)
        return StreamContext(self.download_response, self.download_error)


class SupabaseStorageServiceTests(unittest.TestCase):
    def setUp(self):
        self.secret = "server-only-test-key"
        descriptor, path = tempfile.mkstemp(suffix=".pdf")
        os.close(descriptor)
        self.path = Path(path)
        self.path.write_bytes(b"%PDF-1.7")

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def service(self, client):
        return SupabaseStorageService(
            supabase_url="https://project.supabase.co",
            bucket="private-documents",
            service_role_key=self.secret,
            client_factory=lambda: client,
        )

    def test_successful_upload_streams_and_closes_file_handle(self):
        client = FakeClient()
        self.service(client).upload_file(self.path, "users/a/documents/b/source.pdf", "application/pdf")
        self.assertTrue(client.upload_content.closed)
        self.assertEqual(client.headers[0]["Content-Type"], "application/pdf")

    def test_successful_deletion(self):
        client = FakeClient()
        self.service(client).delete_object("users/a/documents/b/source.pdf")
        self.assertEqual(len(client.headers), 1)

    def test_missing_configuration_is_rejected(self):
        settings = SimpleNamespace(supabase_url=None, supabase_storage_bucket=None, supabase_service_role_key=None)
        with self.assertRaises(SupabaseStorageConfigurationError):
            SupabaseStorageService.from_settings(settings)

    def test_upload_http_failure_is_safe_and_does_not_log_key(self):
        client = FakeClient(upload_response=FakeResponse(500))
        with patch("app.services.supabase_storage_service.logger.warning") as warning:
            with self.assertRaises(SupabaseStorageError) as raised:
                self.service(client).upload_file(self.path, "users/a/documents/b/source.pdf", "application/pdf")
        self.assertEqual(raised.exception.code, "storage_http_failed")
        self.assertNotIn(self.secret, str(raised.exception))
        self.assertNotIn(self.secret, repr(warning.call_args))

    def test_delete_http_failure_is_safe(self):
        client = FakeClient(delete_response=FakeResponse(404))
        with self.assertRaises(SupabaseStorageError) as raised:
            self.service(client).delete_object("users/a/documents/b/source.pdf")
        self.assertEqual(raised.exception.code, "storage_http_failed")

    def test_delete_missing_object_is_success_only_when_explicitly_requested(self):
        client = FakeClient(delete_response=FakeResponse(404))
        self.service(client).delete_object("users/a/documents/b/source.pdf", missing_ok=True)

    def test_timeout_is_safe_and_does_not_expose_authorization(self):
        client = FakeClient(upload_error=httpx.ReadTimeout("provider timeout"))
        with patch("app.services.supabase_storage_service.logger.warning") as warning:
            with self.assertRaises(SupabaseStorageError) as raised:
                self.service(client).upload_file(self.path, "users/a/documents/b/source.pdf", "application/pdf")
        self.assertEqual(raised.exception.code, "storage_timeout")
        self.assertNotIn(self.secret, str(raised.exception))
        self.assertNotIn(self.secret, repr(warning.call_args))

    def test_private_download_streams_to_temp_file_and_context_cleans_it(self):
        client = FakeClient(download_response=FakeDownloadResponse(200, [b"%PDF-", b"downloaded"]))
        service = self.service(client)
        with service.downloaded_object("users/a/documents/b/source.pdf", expected_prefix="users/a/documents/b/") as path:
            self.assertTrue(path.exists())
            self.assertEqual(path.read_bytes(), b"%PDF-downloaded")
            temporary_path = path
        self.assertFalse(temporary_path.exists())

    def test_download_rejects_other_object_prefix_and_http_failure_safely(self):
        client = FakeClient(download_response=FakeDownloadResponse(404))
        service = self.service(client)
        with self.assertRaises(SupabaseStorageError) as raised:
            service.download_object("users/a/documents/b/source.pdf", expected_prefix="users/other/")
        self.assertEqual(raised.exception.code, "storage_object_not_owned")
        with self.assertRaises(SupabaseStorageError) as raised:
            service.download_object("users/a/documents/b/source.pdf", expected_prefix="users/a/documents/b/")
        self.assertEqual(raised.exception.code, "storage_http_failed")
        self.assertNotIn(self.secret, str(raised.exception))

    def test_download_limit_checks_stream_and_removes_partial_file(self):
        client = FakeClient(download_response=FakeDownloadResponse(200, [b"1234", b"5678"]))
        service = SupabaseStorageService(supabase_url="https://project.supabase.co", bucket="private-documents", service_role_key=self.secret, client_factory=lambda: client, max_download_bytes=5)
        with patch.object(service, "_cleanup_download", wraps=service._cleanup_download) as cleanup:
            with self.assertRaises(SupabaseStorageError) as raised:
                service.download_object("users/a/documents/b/source.pdf", expected_prefix="users/a/documents/b/")
        self.assertEqual(raised.exception.code, "storage_download_too_large")
        self.assertFalse(cleanup.call_args.args[0].exists())


if __name__ == "__main__":
    unittest.main()
