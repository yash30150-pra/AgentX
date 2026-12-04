import unittest

from pydantic import ValidationError

from app.core.config import Settings
from app.services.document_chunking_service import ChunkingConfigurationError, chunk_extraction_result
from app.services.text_extraction_service import ExtractionResult


def extracted(text: str, document_format: str = "txt", **metadata) -> ExtractionResult:
    return ExtractionResult(text=text, metadata={"format": document_format, **metadata})


class DocumentChunkingTests(unittest.TestCase):
    def test_short_text_produces_one_ordered_chunk(self):
        chunks = chunk_extraction_result(extracted("A concise business note."), chunk_size_chars=100, overlap_chars=10)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].chunk_index, 0)
        self.assertEqual(chunks[0].text, "A concise business note.")
        self.assertEqual(chunks[0].character_count, len(chunks[0].text))

    def test_long_text_produces_multiple_chunks_with_overlap(self):
        result = extracted("first segment\n\nsecond part\n\nthird part")
        chunks = chunk_extraction_result(result, chunk_size_chars=20, overlap_chars=5)
        self.assertEqual([chunk.chunk_index for chunk in chunks], [0, 1, 2])
        self.assertEqual(chunks[0].text, "first segment")
        self.assertTrue(chunks[1].text.startswith(chunks[0].text[-5:]))
        self.assertTrue(chunks[2].text.startswith(chunks[1].text[-5:]))
        self.assertTrue(all(chunk.character_count <= 20 for chunk in chunks))

    def test_paragraph_then_sentence_then_word_boundaries_are_preferred(self):
        paragraphs = extracted("First paragraph.\n\nSecond paragraph.")
        chunks = chunk_extraction_result(paragraphs, chunk_size_chars=20, overlap_chars=0)
        self.assertEqual([chunk.text for chunk in chunks], ["First paragraph.", "Second paragraph."])

        sentences = extracted("Alpha one. Beta two. Gamma three.")
        chunks = chunk_extraction_result(sentences, chunk_size_chars=21, overlap_chars=0)
        self.assertEqual([chunk.text for chunk in chunks], ["Alpha one. Beta two.", "Gamma three."])

        words = extracted("one two three four five")
        chunks = chunk_extraction_result(words, chunk_size_chars=13, overlap_chars=0)
        self.assertEqual([chunk.text for chunk in chunks], ["one two three", "four five"])

    def test_oversized_paragraph_is_split_without_losing_meaningful_text(self):
        source = "alpha beta gamma delta epsilon zeta eta theta"
        chunks = chunk_extraction_result(extracted(source), chunk_size_chars=16, overlap_chars=0)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.text) <= 16 for chunk in chunks))
        normalized = " ".join(" ".join(chunk.text.split()) for chunk in chunks)
        self.assertEqual(normalized, source)

    def test_empty_and_whitespace_documents_produce_no_chunks(self):
        self.assertEqual(chunk_extraction_result(extracted(""), chunk_size_chars=20, overlap_chars=0), [])
        self.assertEqual(chunk_extraction_result(extracted(" \n\t "), chunk_size_chars=20, overlap_chars=0), [])

    def test_pdf_page_metadata_and_spanning_sources_are_preserved(self):
        result = extracted(
            "Page one text\nPage two text",
            "pdf",
            pages=[{"page_number": 1, "text": "Page one text"}, {"page_number": 2, "text": "Page two text"}],
        )
        combined = chunk_extraction_result(result, chunk_size_chars=40, overlap_chars=0)
        self.assertEqual([source["page_number"] for source in combined[0].source_metadata["sources"]], [1, 2])

        separate = chunk_extraction_result(result, chunk_size_chars=15, overlap_chars=0)
        self.assertEqual(separate[0].source_metadata["sources"][0]["page_number"], 1)
        self.assertEqual(separate[1].source_metadata["sources"][0]["page_number"], 2)

    def test_docx_csv_and_xlsx_source_metadata_are_preserved(self):
        docx = extracted(
            "Opening\nProduct | Price",
            "docx",
            blocks=[
                {"type": "paragraph", "paragraph_number": 1, "text": "Opening"},
                {"type": "table", "table_number": 1, "rows": [{"row_number": 1, "values": ["Product", "Price"]}]},
            ],
        )
        docx_chunks = chunk_extraction_result(docx, chunk_size_chars=50, overlap_chars=0)
        self.assertEqual(docx_chunks[0].source_metadata["sources"][0]["paragraph_number"], 1)
        self.assertEqual(docx_chunks[0].source_metadata["sources"][1]["table_number"], 1)

        csv = extracted("Name | Amount\nAda | 10", "csv", header=["Name", "Amount"], rows=[{"row_number": 2, "values": ["Ada", "10"]}])
        csv_chunks = chunk_extraction_result(csv, chunk_size_chars=50, overlap_chars=0)
        self.assertEqual([source["row_number"] for source in csv_chunks[0].source_metadata["sources"]], [1, 2])
        self.assertTrue(csv_chunks[0].source_metadata["sources"][0]["is_header"])

        xlsx = extracted(
            "Name | Amount\nAda | 10",
            "xlsx",
            sheets=[{"sheet_name": "Revenue", "rows": [{"row_number": 1, "values": ["Name", "Amount"]}, {"row_number": 2, "values": ["Ada", "10"]}]}],
        )
        xlsx_chunks = chunk_extraction_result(xlsx, chunk_size_chars=50, overlap_chars=0)
        self.assertEqual(xlsx_chunks[0].source_metadata["sources"][1], {"format": "xlsx", "sheet_name": "Revenue", "row_number": 2})

    def test_output_is_deterministic_and_indexes_are_sequential(self):
        result = extracted("One. Two. Three. Four.")
        first = chunk_extraction_result(result, chunk_size_chars=10, overlap_chars=2)
        second = chunk_extraction_result(result, chunk_size_chars=10, overlap_chars=2)
        self.assertEqual(first, second)
        self.assertEqual([chunk.chunk_index for chunk in first], list(range(len(first))))

    def test_invalid_configuration_is_rejected_in_service_and_settings(self):
        with self.assertRaises(ChunkingConfigurationError):
            chunk_extraction_result(extracted("text"), chunk_size_chars=10, overlap_chars=10)
        with self.assertRaises(ChunkingConfigurationError):
            chunk_extraction_result(extracted("text"), chunk_size_chars=0, overlap_chars=0)
        with self.assertRaises(ValidationError):
            Settings(document_chunk_size_chars=100, document_chunk_overlap_chars=100)


if __name__ == "__main__":
    unittest.main()
