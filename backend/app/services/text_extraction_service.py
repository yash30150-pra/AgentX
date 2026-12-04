"""Safe, local-file text extraction for the document ingestion pipeline.

This module deliberately has no database, storage, or network dependency.  A
caller must provide a local file produced by the validation/ingestion flow and
the format that flow established; user-controlled filenames are not used to
select a parser.
"""
from __future__ import annotations

import csv
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from docx import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from pypdf import PdfReader
from pypdf.errors import PdfReadError


DocumentFormat = Literal["pdf", "docx", "txt", "csv", "xlsx"]
SUPPORTED_DOCUMENT_FORMATS = frozenset({"pdf", "docx", "txt", "csv", "xlsx"})


class TextExtractionError(ValueError):
    """Safe extraction failure; details are intentionally not client-facing."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class ExtractionLimits:
    """Bounds that keep a single document from consuming unbounded memory."""

    max_input_bytes: int = 10 * 1024 * 1024
    max_extracted_characters: int = 5_000_000
    max_records: int = 100_000


@dataclass(frozen=True)
class ExtractionResult:
    text: str
    metadata: dict[str, Any]


class _TextAccumulator:
    def __init__(self, max_characters: int):
        self._max_characters = max_characters
        self._parts: list[str] = []
        self.length = 0

    def add(self, value: str) -> None:
        self.length += len(value)
        if self.length > self._max_characters:
            raise TextExtractionError(
                "extraction_limit_exceeded",
                "The document contains more extractable text than this service can process.",
            )
        self._parts.append(value)

    def value(self) -> str:
        return "".join(self._parts)


def extract_text(
    local_path: Path | str,
    document_format: DocumentFormat | str,
    *,
    limits: ExtractionLimits | None = None,
) -> ExtractionResult:
    """Extract text and source metadata from one validated local document.

    The return value is intentionally structured for a later chunking stage.
    It does not persist or log document text.
    """
    limits = limits or ExtractionLimits()
    path = Path(local_path)
    normalized_format = str(document_format).lower().lstrip(".")
    _validate_input(path, normalized_format, limits)

    if normalized_format == "pdf":
        return _extract_pdf(path, limits)
    if normalized_format == "docx":
        return _extract_docx(path, limits)
    if normalized_format == "txt":
        return _extract_txt(path, limits)
    if normalized_format == "csv":
        return _extract_csv(path, limits)
    if normalized_format == "xlsx":
        return _extract_xlsx(path, limits)
    # `_validate_input` rejects this first.  Keep a defensive guard if formats
    # are extended in the future.
    raise TextExtractionError("unsupported_format", "This document format is not supported.")


def _validate_input(path: Path, document_format: str, limits: ExtractionLimits) -> None:
    if document_format not in SUPPORTED_DOCUMENT_FORMATS:
        raise TextExtractionError("unsupported_format", "This document format is not supported.")
    if not path.is_file():
        raise TextExtractionError("source_file_missing", "The document source file is unavailable.")
    try:
        if path.stat().st_size > limits.max_input_bytes:
            raise TextExtractionError("input_too_large", "The document exceeds the extraction size limit.")
    except OSError as exc:
        raise TextExtractionError("source_file_unreadable", "The document source file cannot be read.") from exc


def _extract_pdf(path: Path, limits: ExtractionLimits) -> ExtractionResult:
    try:
        # Reject obvious non-PDF input before pypdf can emit parser diagnostics
        # containing a source-file prefix.
        with path.open("rb") as source:
            if source.read(5) != b"%PDF-":
                raise TextExtractionError("malformed_pdf", "The PDF document could not be read.")
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise TextExtractionError("encrypted_pdf", "Encrypted PDF documents cannot be processed.")
        accumulator = _TextAccumulator(limits.max_extracted_characters)
        pages: list[dict[str, Any]] = []
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                raise TextExtractionError("pdf_extraction_failed", "Text could not be extracted from this PDF.") from exc
            accumulator.add(page_text)
            if page_number < len(reader.pages):
                accumulator.add("\n")
            pages.append({"page_number": page_number, "text": page_text})
        return ExtractionResult(
            text=accumulator.value(),
            metadata={"format": "pdf", "page_count": len(pages), "pages": pages, "has_extractable_text": bool(accumulator.length)},
        )
    except TextExtractionError:
        raise
    except (PdfReadError, OSError, ValueError) as exc:
        raise TextExtractionError("malformed_pdf", "The PDF document could not be read.") from exc


def _extract_docx(path: Path, limits: ExtractionLimits) -> ExtractionResult:
    try:
        document = DocxDocument(path)
        accumulator = _TextAccumulator(limits.max_extracted_characters)
        blocks: list[dict[str, Any]] = []
        paragraph_number = 0
        table_number = 0
        # Iterate the document body in XML order so a later chunker can retain
        # the practical order of paragraphs and tables.
        for child in document.element.body.iterchildren():
            if isinstance(child, CT_P):
                paragraph_number += 1
                text = Paragraph(child, document).text
                accumulator.add(text)
                accumulator.add("\n")
                blocks.append({"type": "paragraph", "paragraph_number": paragraph_number, "text": text})
            elif isinstance(child, CT_Tbl):
                table_number += 1
                table = Table(child, document)
                rows: list[dict[str, Any]] = []
                for row_number, row in enumerate(table.rows, start=1):
                    values = [cell.text for cell in row.cells]
                    rendered = " | ".join(values)
                    accumulator.add(rendered)
                    accumulator.add("\n")
                    rows.append({"row_number": row_number, "values": values})
                blocks.append({"type": "table", "table_number": table_number, "rows": rows})
        return ExtractionResult(
            text=accumulator.value().rstrip("\n"),
            metadata={"format": "docx", "paragraph_count": paragraph_number, "table_count": table_number, "blocks": blocks},
        )
    except TextExtractionError:
        raise
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile) as exc:
        raise TextExtractionError("malformed_docx", "The DOCX document could not be read.") from exc


def _extract_txt(path: Path, limits: ExtractionLimits) -> ExtractionResult:
    # utf-8-sig consumes a BOM while retaining lossless UTF-8 behaviour.  A
    # cp1252 fallback is explicit in metadata so callers know the source was
    # not UTF-8; it avoids replacement-character corruption.
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            accumulator = _TextAccumulator(limits.max_extracted_characters)
            with path.open("r", encoding=encoding, errors="strict", newline="") as source:
                while block := source.read(64 * 1024):
                    accumulator.add(block)
            return ExtractionResult(
                text=accumulator.value(),
                metadata={"format": "txt", "encoding": encoding, "character_count": accumulator.length},
            )
        except UnicodeDecodeError:
            continue
        except TextExtractionError:
            raise
        except OSError as exc:
            raise TextExtractionError("source_file_unreadable", "The text document could not be read.") from exc
    raise TextExtractionError("text_decode_failed", "The text document is not supported by available safe decoders.")


def _extract_csv(path: Path, limits: ExtractionLimits) -> ExtractionResult:
    try:
        accumulator = _TextAccumulator(limits.max_extracted_characters)
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8-sig", errors="strict", newline="") as source:
            reader = csv.reader(source)
            header = next(reader, None)
            if header is not None:
                accumulator.add(" | ".join(header))
                accumulator.add("\n")
            for row_number, row in enumerate(reader, start=2):
                if len(rows) >= limits.max_records:
                    raise TextExtractionError("extraction_limit_exceeded", "The document has too many records to process.")
                rendered = " | ".join(row)
                accumulator.add(rendered)
                accumulator.add("\n")
                rows.append({"row_number": row_number, "values": row})
        return ExtractionResult(
            text=accumulator.value().rstrip("\n"),
            metadata={"format": "csv", "header": header or [], "row_count": len(rows), "rows": rows},
        )
    except TextExtractionError:
        raise
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        raise TextExtractionError("malformed_csv", "The CSV document could not be read.") from exc


def _extract_xlsx(path: Path, limits: ExtractionLimits) -> ExtractionResult:
    workbook = None
    try:
        # read_only keeps worksheet cells streamed; data_only=False returns
        # formula source rather than evaluating anything.
        workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        accumulator = _TextAccumulator(limits.max_extracted_characters)
        sheets: list[dict[str, Any]] = []
        records = 0
        for worksheet in workbook.worksheets:
            rows: list[dict[str, Any]] = []
            for row_number, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
                if records >= limits.max_records:
                    raise TextExtractionError("extraction_limit_exceeded", "The workbook has too many records to process.")
                values = ["" if value is None else str(value) for value in row]
                accumulator.add(" | ".join(values))
                accumulator.add("\n")
                rows.append({"row_number": row_number, "values": values})
                records += 1
            sheets.append({"sheet_name": worksheet.title, "row_count": len(rows), "rows": rows})
        return ExtractionResult(
            text=accumulator.value().rstrip("\n"),
            metadata={"format": "xlsx", "sheet_count": len(sheets), "sheets": sheets},
        )
    except TextExtractionError:
        raise
    except (OSError, ValueError, KeyError, AttributeError, TypeError, zipfile.BadZipFile) as exc:
        raise TextExtractionError("malformed_xlsx", "The XLSX workbook could not be read.") from exc
    finally:
        if workbook is not None:
            workbook.close()
