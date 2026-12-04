import hashlib
import unittest
from pathlib import Path

from app.services.file_validation_service import FileValidationError, safe_display_filename, validated_pdf_upload


class FakeUpload:
    def __init__(self, filename: str, content_type: str, content: bytes):
        self.filename = filename
        self.content_type = content_type
        self._content = content
        self._offset = 0
        self.read_sizes: list[int] = []

    async def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if self._offset >= len(self._content):
            return b""
        end = len(self._content) if size < 0 else self._offset + size
        block = self._content[self._offset:end]
        self._offset += len(block)
        return block


def run_immediate(coroutine):
    """Drive fake-upload coroutines without creating a Windows event loop."""
    try:
        coroutine.send(None)
    except StopIteration as completed:
        return completed.value
    raise AssertionError("The fake upload unexpectedly awaited external I/O")


class FileValidationTests(unittest.TestCase):
    def test_valid_pdf_is_streamed_hashed_and_cleaned_up(self):
        content = b"%PDF-1.7\n" + (b"A" * 200)
        upload = FakeUpload("report.pdf", "application/pdf", content)

        manager = validated_pdf_upload(upload, max_bytes=1024, chunk_bytes=32)
        result = run_immediate(manager.__aenter__())
        self.assertTrue(result.temporary_path.exists())
        self.assertEqual(result.original_filename, "report.pdf")
        self.assertEqual(result.size_bytes, len(content))
        self.assertEqual(result.checksum_sha256, hashlib.sha256(content).hexdigest())
        temporary_path = result.temporary_path
        run_immediate(manager.__aexit__(None, None, None))
        self.assertFalse(temporary_path.exists())
        self.assertTrue(all(size == 32 for size in upload.read_sizes))

    def test_invalid_pdf_signature_is_rejected_and_cleaned_up(self):
        upload = FakeUpload("report.pdf", "application/pdf", b"not a PDF")

        with self.assertRaisesRegex(FileValidationError, "not a valid PDF") as raised:
            run_immediate(validated_pdf_upload(upload, max_bytes=1024, chunk_bytes=32).__aenter__())
        self.assertEqual(raised.exception.code, "invalid_file_signature")

    def test_unsupported_extension_is_rejected_before_streaming(self):
        upload = FakeUpload("report.exe", "application/pdf", b"%PDF-1.7")

        with self.assertRaisesRegex(FileValidationError, "Only PDF") as raised:
            run_immediate(validated_pdf_upload(upload, max_bytes=1024, chunk_bytes=32).__aenter__())
        self.assertEqual(raised.exception.code, "unsupported_file_type")
        self.assertEqual(upload.read_sizes, [])

    def test_non_pdf_declared_mime_is_rejected_before_streaming(self):
        upload = FakeUpload("report.pdf", "text/plain", b"%PDF-1.7")

        with self.assertRaises(FileValidationError) as raised:
            run_immediate(validated_pdf_upload(upload, max_bytes=1024, chunk_bytes=32).__aenter__())
        self.assertEqual(raised.exception.code, "invalid_content_type")
        self.assertEqual(upload.read_sizes, [])

    def test_oversized_upload_is_rejected_while_streaming(self):
        upload = FakeUpload("large.pdf", "application/pdf", b"%PDF-1.7" + (b"x" * 100))

        with self.assertRaisesRegex(FileValidationError, "exceeds") as raised:
            run_immediate(validated_pdf_upload(upload, max_bytes=50, chunk_bytes=16).__aenter__())
        self.assertEqual(raised.exception.code, "file_too_large")
        self.assertTrue(all(size == 16 for size in upload.read_sizes))

    def test_filename_is_metadata_only_and_path_safe(self):
        self.assertEqual(safe_display_filename("..\\..\\sensitive.pdf"), "sensitive.pdf")
        self.assertEqual(safe_display_filename("/tmp/other.pdf"), "other.pdf")
        self.assertEqual(safe_display_filename("\x00"), "upload.pdf")


if __name__ == "__main__":
    unittest.main()
