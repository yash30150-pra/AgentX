import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from docx import Document as DocxDocument
from openpyxl import Workbook
from pypdf import PdfWriter

from app.services.text_extraction_service import ExtractionLimits, TextExtractionError, extract_text


class _FakePage:
    def __init__(self, text: str):
        self.text = text

    def extract_text(self) -> str:
        return self.text


class _FakePdfReader:
    is_encrypted = False

    def __init__(self, _path: Path):
        self.pages = [_FakePage("First page"), _FakePage("Second page")]


class _EmptyPdfReader:
    is_encrypted = False

    def __init__(self, _path: Path):
        self.pages = [_FakePage("")]


class TextExtractionTests(unittest.TestCase):
    def setUp(self):
        project_temp = Path(__file__).parents[2] / ".tmp"
        project_temp.mkdir(exist_ok=True)
        self.workspace = tempfile.TemporaryDirectory(dir=project_temp)
        self.path = Path(self.workspace.name)

    def tearDown(self):
        self.workspace.cleanup()

    def test_pdf_extracts_multiple_pages_with_page_metadata(self):
        source = self.path / "sample.pdf"
        source.write_bytes(b"%PDF-1.7\n")
        with patch("app.services.text_extraction_service.PdfReader", _FakePdfReader):
            result = extract_text(source, "pdf")
        self.assertEqual(result.text, "First page\nSecond page")
        self.assertEqual(result.metadata["page_count"], 2)
        self.assertEqual(result.metadata["pages"][1]["page_number"], 2)

    def test_empty_pdf_page_is_reported_without_claiming_ocr(self):
        source = self.path / "empty.pdf"
        source.write_bytes(b"%PDF-1.7\n")
        with patch("app.services.text_extraction_service.PdfReader", _EmptyPdfReader):
            result = extract_text(source, "pdf")
        self.assertEqual(result.text, "")
        self.assertFalse(result.metadata["has_extractable_text"])

    def test_encrypted_pdf_is_rejected(self):
        source = self.path / "encrypted.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.encrypt("password")
        with source.open("wb") as handle:
            writer.write(handle)
        with self.assertRaises(TextExtractionError) as raised:
            extract_text(source, "pdf")
        self.assertEqual(raised.exception.code, "encrypted_pdf")

    def test_malformed_pdf_is_rejected_safely(self):
        source = self.path / "broken.pdf"
        source.write_bytes(b"not a pdf")
        with self.assertRaises(TextExtractionError) as raised:
            extract_text(source, "pdf")
        self.assertEqual(raised.exception.code, "malformed_pdf")

    def test_docx_extracts_paragraphs_and_tables_in_body_order(self):
        source = self.path / "report.docx"
        document = DocxDocument()
        document.add_paragraph("Introduction")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Name"
        table.cell(0, 1).text = "Value"
        document.add_paragraph("Conclusion")
        document.save(source)

        result = extract_text(source, "docx")
        self.assertEqual(result.text, "Introduction\nName | Value\nConclusion")
        self.assertEqual([block["type"] for block in result.metadata["blocks"]], ["paragraph", "table", "paragraph"])

    def test_txt_supports_utf8_and_bom(self):
        utf8 = self.path / "plain.txt"
        utf8.write_text("Hello café", encoding="utf-8")
        bom = self.path / "bom.txt"
        bom.write_text("Hello BOM", encoding="utf-8-sig")
        self.assertEqual(extract_text(utf8, "txt").text, "Hello café")
        bom_result = extract_text(bom, "txt")
        self.assertEqual(bom_result.text, "Hello BOM")
        self.assertEqual(bom_result.metadata["encoding"], "utf-8-sig")

    def test_csv_preserves_header_rows_and_quoted_values(self):
        source = self.path / "customers.csv"
        source.write_text('name,notes\nAda,"Likes, commas"\n', encoding="utf-8")
        result = extract_text(source, "csv")
        self.assertEqual(result.metadata["header"], ["name", "notes"])
        self.assertEqual(result.metadata["rows"][0], {"row_number": 2, "values": ["Ada", "Likes, commas"]})
        self.assertIn("Ada | Likes, commas", result.text)

    def test_xlsx_extracts_multiple_sheets_empty_cells_and_closes_workbook(self):
        source = self.path / "workbook.xlsx"
        workbook = Workbook()
        main = workbook.active
        main.title = "Overview"
        main.append(["Name", None, "Formula"])
        main.append(["Ada", "", "=1+1"])
        second = workbook.create_sheet("Details")
        second.append(["Status"])
        workbook.save(source)

        from openpyxl import load_workbook

        read_only_workbook = load_workbook(source, read_only=True, data_only=False, keep_links=False)
        original_close = read_only_workbook.close
        close = Mock(wraps=original_close)
        read_only_workbook.close = close
        with patch("app.services.text_extraction_service.load_workbook", return_value=read_only_workbook):
            result = extract_text(source, "xlsx")
        self.assertEqual(result.metadata["sheet_count"], 2)
        self.assertEqual(result.metadata["sheets"][0]["sheet_name"], "Overview")
        self.assertEqual(result.metadata["sheets"][0]["rows"][0]["values"], ["Name", "", "Formula"])
        self.assertIn("=1+1", result.text)
        close.assert_called_once()

    def test_malformed_office_files_are_rejected_safely(self):
        for suffix, document_format, code in (("docx", "docx", "malformed_docx"), ("xlsx", "xlsx", "malformed_xlsx")):
            source = self.path / f"broken.{suffix}"
            source.write_bytes(b"not an office archive")
            with self.assertRaises(TextExtractionError) as raised:
                extract_text(source, document_format)
            self.assertEqual(raised.exception.code, code)

    def test_unsupported_format_and_limits_are_rejected(self):
        source = self.path / "data.bin"
        source.write_bytes(b"text")
        with self.assertRaises(TextExtractionError) as raised:
            extract_text(source, "bin")
        self.assertEqual(raised.exception.code, "unsupported_format")

        text = self.path / "large.txt"
        text.write_text("12345", encoding="utf-8")
        with self.assertRaises(TextExtractionError) as raised:
            extract_text(text, "txt", limits=ExtractionLimits(max_input_bytes=4))
        self.assertEqual(raised.exception.code, "input_too_large")


if __name__ == "__main__":
    unittest.main()
