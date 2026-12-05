import unittest
import zipfile
from io import BytesIO
from app.services.file_validation_service import validated_document_upload,FileValidationError
from tests.test_knowledge_pipeline import Upload,synthetic_document


class DocumentFormatTests(unittest.IsolatedAsyncioTestCase):
    async def test_supported_formats_stream_and_cleanup(self):
        for extension in ('pdf','docx','txt','csv','xlsx'):
            with self.subTest(extension=extension):
                data=synthetic_document(extension)
                async with validated_document_upload(Upload(extension,data),max_bytes=1024*1024,chunk_bytes=31) as validated:
                    path=validated.temporary_path
                    self.assertTrue(path.exists());self.assertEqual(validated.size_bytes,len(data))
                    self.assertEqual(path.suffix,'.'+extension)
                self.assertFalse(path.exists())

    async def test_format_mismatch_binary_text_and_size_are_rejected(self):
        samples=[Upload('txt',b'%PDF-invalid'),Upload('txt',b'bad\x00text'),Upload('txt',b'\xff'),Upload('docx',synthetic_document('xlsx'))]
        package=BytesIO(synthetic_document('docx'))
        with zipfile.ZipFile(package,'a') as archive:archive.writestr('word/vbaProject.bin',b'synthetic macro marker')
        samples.append(Upload('docx',package.getvalue()))
        for sample in samples:
            with self.assertRaises(FileValidationError):
                async with validated_document_upload(sample,max_bytes=1024*1024,chunk_bytes=31):self.fail('Invalid document accepted')
        with self.assertRaises(FileValidationError) as failure:
            async with validated_document_upload(Upload('txt',b'a'*101),max_bytes=100,chunk_bytes=31):pass
        self.assertEqual(failure.exception.code,'file_too_large')
