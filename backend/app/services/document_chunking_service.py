"""Deterministic, metadata-preserving chunks for extracted documents.

The chunker operates only on :class:`ExtractionResult` values.  It does not
persist data, fetch files, or call a model; those responsibilities belong to
later document-processing phases.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.services.text_extraction_service import ExtractionResult


class ChunkingConfigurationError(ValueError):
    """Safe configuration error for callers to map without source text."""


@dataclass(frozen=True)
class DocumentTextChunk:
    chunk_index: int
    text: str
    source_metadata: dict[str, Any]
    character_count: int


@dataclass(frozen=True)
class _SourceUnit:
    text: str
    source: dict[str, Any]


@dataclass(frozen=True)
class _Segment:
    text: str
    sources: tuple[dict[str, Any], ...]


def chunk_extraction_result(
    extraction: ExtractionResult,
    *,
    chunk_size_chars: int | None = None,
    overlap_chars: int | None = None,
    settings: Settings | None = None,
) -> list[DocumentTextChunk]:
    """Return ordered chunks of an extraction result.

    Character limits are deliberately character-based, not token estimates.
    Explicit arguments take precedence over configuration, which makes the
    component deterministic and straightforward to test.
    """
    settings = settings or get_settings()
    size = settings.document_chunk_size_chars if chunk_size_chars is None else chunk_size_chars
    overlap = settings.document_chunk_overlap_chars if overlap_chars is None else overlap_chars
    _validate_configuration(size, overlap)

    segments: list[_Segment] = []
    for unit in _source_units(extraction):
        if not unit.text or not unit.text.strip():
            continue
        for part in _split_at_safe_boundaries(unit.text, size):
            if part.strip():
                segments.append(_Segment(text=part, sources=(unit.source,)))
    if not segments:
        return []

    return _pack_segments(segments, size, overlap)


def _validate_configuration(chunk_size_chars: int, overlap_chars: int) -> None:
    if not isinstance(chunk_size_chars, int) or isinstance(chunk_size_chars, bool) or chunk_size_chars <= 0:
        raise ChunkingConfigurationError("Chunk size must be a positive integer.")
    if not isinstance(overlap_chars, int) or isinstance(overlap_chars, bool) or overlap_chars < 0:
        raise ChunkingConfigurationError("Chunk overlap must be a non-negative integer.")
    if overlap_chars >= chunk_size_chars:
        raise ChunkingConfigurationError("Chunk overlap must be smaller than chunk size.")


def _source_units(extraction: ExtractionResult) -> list[_SourceUnit]:
    metadata = extraction.metadata or {}
    document_format = metadata.get("format")
    if document_format == "pdf":
        return [
            _SourceUnit(page.get("text", ""), {"format": "pdf", "page_number": page.get("page_number")})
            for page in metadata.get("pages", [])
        ]
    if document_format == "docx":
        units: list[_SourceUnit] = []
        for block in metadata.get("blocks", []):
            if block.get("type") == "paragraph":
                units.append(
                    _SourceUnit(
                        block.get("text", ""),
                        {"format": "docx", "source_type": "paragraph", "paragraph_number": block.get("paragraph_number")},
                    )
                )
            elif block.get("type") == "table":
                for row in block.get("rows", []):
                    units.append(
                        _SourceUnit(
                            " | ".join(str(value) for value in row.get("values", [])),
                            {
                                "format": "docx",
                                "source_type": "table_row",
                                "table_number": block.get("table_number"),
                                "row_number": row.get("row_number"),
                            },
                        )
                    )
        return units
    if document_format == "csv":
        units = []
        header = metadata.get("header", [])
        if header:
            units.append(_SourceUnit(" | ".join(str(value) for value in header), {"format": "csv", "row_number": 1, "is_header": True}))
        for row in metadata.get("rows", []):
            units.append(
                _SourceUnit(
                    " | ".join(str(value) for value in row.get("values", [])),
                    {"format": "csv", "row_number": row.get("row_number"), "is_header": False, "header": header},
                )
            )
        return units
    if document_format == "xlsx":
        units = []
        for sheet in metadata.get("sheets", []):
            sheet_name = sheet.get("sheet_name")
            for row in sheet.get("rows", []):
                units.append(
                    _SourceUnit(
                        " | ".join(str(value) for value in row.get("values", [])),
                        {"format": "xlsx", "sheet_name": sheet_name, "row_number": row.get("row_number")},
                    )
                )
        return units
    # TXT and future simple formats retain deterministic positions in the
    # complete extracted text.  Split on paragraphs before smaller boundaries.
    return _plain_text_units(extraction.text, str(document_format or "txt"))


def _plain_text_units(text: str, document_format: str) -> list[_SourceUnit]:
    units: list[_SourceUnit] = []
    cursor = 0
    for match in re.finditer(r"(?:.*?)(?:\n\s*\n|\Z)", text, flags=re.DOTALL):
        value = match.group(0)
        if not value:
            continue
        content = value.rstrip("\n")
        start = cursor
        cursor += len(value)
        if content.strip():
            units.append(
                _SourceUnit(
                    content,
                    {"format": document_format, "character_start": start, "character_end": start + len(content)},
                )
            )
    return units


def _split_at_safe_boundaries(text: str, maximum: int) -> list[str]:
    """Split only when needed, preferring paragraph, sentence, then word ends."""
    remaining = text.strip()
    pieces: list[str] = []
    while len(remaining) > maximum:
        boundary = _best_boundary(remaining, maximum)
        piece = remaining[:boundary].rstrip()
        if not piece:
            # A single uninterrupted word exceeds the limit, so a character
            # boundary is unavoidable and is the only case we split a word.
            boundary = maximum
            piece = remaining[:boundary]
        pieces.append(piece)
        remaining = remaining[boundary:].lstrip()
    if remaining.strip():
        pieces.append(remaining)
    return pieces


def _best_boundary(text: str, maximum: int) -> int:
    window = text[: maximum + 1]
    # Prefer ending after a paragraph/sentence delimiter, otherwise after a
    # whitespace character.  Delimiters stay with the preceding chunk.
    candidates = [match.end() for match in re.finditer(r"\n\s*\n", window)]
    if candidates:
        return max(candidates)
    candidates = [match.end() for match in re.finditer(r"[.!?](?=\s|$)", window)]
    if candidates:
        return max(candidates)
    candidates = [match.end() for match in re.finditer(r"\s+", window)]
    if candidates:
        return max(candidates)
    return maximum


def _pack_segments(segments: list[_Segment], maximum: int, overlap: int) -> list[DocumentTextChunk]:
    chunks: list[DocumentTextChunk] = []
    current: list[_Segment] = []

    for segment in segments:
        current_text = _join_segments(current)
        separator = "\n\n" if current else ""
        if current_text and len(current_text) + len(separator) + len(segment.text) > maximum:
            chunks.append(_make_chunk(len(chunks), current_text, _sources_from_segments(current)))
            # Reserve room for the separator and incoming source segment.
            retained_overlap = min(overlap, max(0, maximum - len(segment.text) - 2))
            overlap_text = _overlap_tail(current_text, retained_overlap)
            overlap_sources = _sources_for_tail(current, len(current_text), retained_overlap)
            current = [_Segment(overlap_text, tuple(overlap_sources))] if overlap_text else []

        current.append(segment)

    current_text = _join_segments(current)
    if current_text.strip():
        chunks.append(_make_chunk(len(chunks), current_text, _sources_from_segments(current)))
    return chunks


def _overlap_tail(text: str, overlap: int) -> str:
    if overlap <= 0:
        return ""
    return text[-overlap:]


def _join_segments(segments: list[_Segment]) -> str:
    return "\n\n".join(segment.text for segment in segments)


def _sources_from_segments(segments: list[_Segment]) -> list[dict[str, Any]]:
    sources: list[dict[str, Any]] = []
    for segment in segments:
        for value in segment.sources:
            if value not in sources:
                sources.append(value)
    return sources


def _sources_for_tail(segments: list[_Segment], total_length: int, tail_length: int) -> list[dict[str, Any]]:
    """Find the source units whose text intersects the retained overlap."""
    if tail_length <= 0:
        return []
    tail_start = total_length - tail_length
    position = 0
    relevant: list[dict[str, Any]] = []
    for index, segment in enumerate(segments):
        segment_end = position + len(segment.text)
        if segment_end > tail_start:
            for source in segment.sources:
                if source not in relevant:
                    relevant.append(source)
        position = segment_end + (2 if index < len(segments) - 1 else 0)
    return relevant


def _make_chunk(index: int, text: str, sources: list[dict[str, Any]]) -> DocumentTextChunk:
    return DocumentTextChunk(
        chunk_index=index,
        text=text,
        source_metadata={"sources": [dict(source) for source in sources]},
        character_count=len(text),
    )
