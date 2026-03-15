"""
Tests for IngestionAgent OCR configuration (Task 5.1)
"""
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path


# ---------------------------------------------------------------------------
# extract_text_from_image — unit tests
# ---------------------------------------------------------------------------

class TestExtractTextFromImage:
    """Tests for the module-level extract_text_from_image utility."""

    def test_raises_file_not_found(self, tmp_path):
        from backend.app.agents.ingestion_agent import extract_text_from_image
        with pytest.raises(FileNotFoundError):
            extract_text_from_image(str(tmp_path / "nonexistent.png"))

    def test_raises_value_error_for_unsupported_format(self, tmp_path):
        from backend.app.agents.ingestion_agent import extract_text_from_image
        pdf_file = tmp_path / "doc.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")
        with pytest.raises(ValueError, match="Unsupported image format"):
            extract_text_from_image(str(pdf_file))

    def test_raises_runtime_error_when_ocr_unavailable(self, tmp_path):
        """When pytesseract/Pillow are missing, a clear RuntimeError is raised."""
        import backend.app.agents.ingestion_agent as module
        original = module.OCR_AVAILABLE
        try:
            module.OCR_AVAILABLE = False
            png_file = tmp_path / "scan.png"
            png_file.write_bytes(b"fake")
            with pytest.raises(RuntimeError, match="Tesseract OCR is not available"):
                module.extract_text_from_image(str(png_file))
        finally:
            module.OCR_AVAILABLE = original

    def test_extracts_text_from_png(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "report.png"
        png_file.write_bytes(b"fake png")

        mock_img = MagicMock()
        mock_tess = MagicMock()
        mock_image_cls = MagicMock()
        mock_image_cls.open.return_value = mock_img
        mock_tess.image_to_string.return_value = "  Blood pressure: 120/80  "

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(png_file))

        assert result == "Blood pressure: 120/80"
        mock_image_cls.open.assert_called_once_with(str(png_file))

    def test_extracts_text_from_jpg(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        jpg_file = tmp_path / "scan.jpg"
        jpg_file.write_bytes(b"fake jpg")

        mock_img = MagicMock()
        mock_tess = MagicMock()
        mock_image_cls = MagicMock()
        mock_image_cls.open.return_value = mock_img
        mock_tess.image_to_string.return_value = "Hemoglobin: 14 g/dL"

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(jpg_file))

        assert result == "Hemoglobin: 14 g/dL"

    def test_tesseract_not_found_raises_runtime_error(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess = MagicMock()
        mock_image_cls = MagicMock()
        mock_image_cls.open.return_value = MagicMock()
        mock_tess.TesseractNotFoundError = Exception
        mock_tess.image_to_string.side_effect = Exception("not found")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            with pytest.raises(RuntimeError, match="Tesseract executable not found"):
                module.extract_text_from_image(str(png_file))


# ---------------------------------------------------------------------------
# IngestionAgent — unit tests
# ---------------------------------------------------------------------------

class TestIngestionAgent:
    """Tests for the IngestionAgent class."""

    def test_init_sets_ocr_language(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent(ocr_language="fra")
        assert agent.ocr_language == "fra"

    def test_init_default_language_is_eng(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent.ocr_language == "eng"

    def test_is_image_returns_true_for_jpg(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent._is_image("scan.jpg") is True
        assert agent._is_image("scan.jpeg") is True

    def test_is_image_returns_true_for_png(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent._is_image("report.png") is True

    def test_is_image_returns_false_for_pdf(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent._is_image("report.pdf") is False

    @pytest.mark.anyio
    async def test_process_document_routes_image_to_ocr(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR result") as mock_ocr:
            result = await agent.process_document(str(png_file), "report-1", "user-1")

        assert result == "OCR result"
        mock_ocr.assert_called_once_with(str(png_file))

    @pytest.mark.anyio
    async def test_process_document_returns_none_for_pdf(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()

        pdf_file = tmp_path / "doc.pdf"
        pdf_file.write_bytes(b"%PDF")

        with patch.object(agent, "extract_text_from_pdf", return_value="PDF text"):
            result = await agent.process_document(str(pdf_file), "report-2", "user-1")
        assert result == "PDF text"


# ---------------------------------------------------------------------------
# extract_text_from_pdf — unit tests (Task 5.2)
# ---------------------------------------------------------------------------

class TestExtractTextFromPdf:
    """Tests for the module-level extract_text_from_pdf utility."""

    def test_raises_file_not_found(self, tmp_path):
        from backend.app.agents.ingestion_agent import extract_text_from_pdf
        with pytest.raises(FileNotFoundError):
            extract_text_from_pdf(str(tmp_path / "nonexistent.pdf"))

    def test_raises_value_error_for_non_pdf(self, tmp_path):
        from backend.app.agents.ingestion_agent import extract_text_from_pdf
        png_file = tmp_path / "image.png"
        png_file.write_bytes(b"fake")
        with pytest.raises(ValueError, match="Expected a PDF file"):
            extract_text_from_pdf(str(png_file))

    def test_raises_runtime_error_when_pdfplumber_unavailable(self, tmp_path):
        import backend.app.agents.ingestion_agent as module
        original = module.PDF_AVAILABLE
        try:
            module.PDF_AVAILABLE = False
            pdf_file = tmp_path / "doc.pdf"
            pdf_file.write_bytes(b"%PDF-1.4")
            with pytest.raises(RuntimeError, match="pdfplumber is not available"):
                module.extract_text_from_pdf(str(pdf_file))
        finally:
            module.PDF_AVAILABLE = original

    def test_extracts_text_from_pdf_pages(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_page1 = MagicMock()
        mock_page1.extract_text.return_value = "Patient: John Doe\nDate: 2024-01-15"
        mock_page2 = MagicMock()
        mock_page2.extract_text.return_value = "Hemoglobin: 14 g/dL"

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page1, mock_page2]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.return_value = mock_pdf

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "Patient: John Doe" in result
        assert "Hemoglobin: 14 g/dL" in result

    def test_returns_empty_string_for_image_only_pdf(self, tmp_path):
        """Image-only PDFs (no selectable text) return empty string."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "scan.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = None  # image-only page

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.return_value = mock_pdf

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert result == ""

    def test_normalizes_excessive_newlines(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Line 1\n\n\n\n\nLine 2"

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.return_value = mock_pdf

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        # 3+ consecutive newlines collapsed to 2
        assert "\n\n\n" not in result
        assert "Line 1" in result
        assert "Line 2" in result

    def test_propagates_extraction_exception(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "corrupt.pdf"
        pdf_file.write_bytes(b"not a real pdf")

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.side_effect = Exception("corrupt PDF")

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            with pytest.raises(Exception, match="corrupt PDF"):
                module.extract_text_from_pdf(str(pdf_file))


class TestIngestionAgentPdf:
    """Tests for IngestionAgent PDF extraction methods (Task 5.2)."""

    def test_is_pdf_returns_true_for_pdf(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent._is_pdf("report.pdf") is True
        assert agent._is_pdf("REPORT.PDF") is True

    def test_is_pdf_returns_false_for_image(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent._is_pdf("scan.png") is False
        assert agent._is_pdf("scan.jpg") is False

    def test_extract_text_from_pdf_delegates_to_module_function(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        import backend.app.agents.ingestion_agent as module

        agent = IngestionAgent()
        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        with patch.object(module, "extract_text_from_pdf", return_value="PDF content") as mock_fn:
            result = agent.extract_text_from_pdf(str(pdf_file))

        assert result == "PDF content"
        mock_fn.assert_called_once_with(str(pdf_file))

    @pytest.mark.anyio
    async def test_process_document_routes_pdf_to_pdfplumber(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        with patch.object(agent, "extract_text_from_pdf", return_value="PDF text") as mock_pdf:
            result = await agent.process_document(str(pdf_file), "report-3", "user-1")

        assert result == "PDF text"
        mock_pdf.assert_called_once_with(str(pdf_file))

    @pytest.mark.anyio
    async def test_process_document_still_routes_image_to_ocr(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR text") as mock_ocr:
            result = await agent.process_document(str(png_file), "report-4", "user-1")

        assert result == "OCR text"
        mock_ocr.assert_called_once_with(str(png_file))


# ---------------------------------------------------------------------------
# clean_text — unit tests (Task 5.4)
# ---------------------------------------------------------------------------

class TestCleanText:
    """Tests for the module-level clean_text function."""

    def test_none_returns_empty_string(self):
        from backend.app.agents.ingestion_agent import clean_text
        assert clean_text(None) == ""

    def test_empty_string_returns_empty_string(self):
        from backend.app.agents.ingestion_agent import clean_text
        assert clean_text("") == ""

    def test_strips_leading_trailing_whitespace(self):
        from backend.app.agents.ingestion_agent import clean_text
        assert clean_text("  hello  ") == "hello"

    def test_collapses_multiple_spaces(self):
        from backend.app.agents.ingestion_agent import clean_text
        assert clean_text("blood  pressure:   120/80") == "blood pressure: 120/80"

    def test_collapses_tabs(self):
        from backend.app.agents.ingestion_agent import clean_text
        assert clean_text("col1\t\tcol2") == "col1 col2"

    def test_collapses_excessive_newlines(self):
        from backend.app.agents.ingestion_agent import clean_text
        result = clean_text("Line 1\n\n\n\n\nLine 2")
        assert "\n\n\n" not in result
        assert "Line 1" in result
        assert "Line 2" in result

    def test_exactly_two_newlines_preserved(self):
        from backend.app.agents.ingestion_agent import clean_text
        result = clean_text("Para 1\n\nPara 2")
        assert result == "Para 1\n\nPara 2"

    def test_removes_null_bytes(self):
        from backend.app.agents.ingestion_agent import clean_text
        # Null byte is removed; no space is inserted between adjacent chars
        assert clean_text("hello\x00world") == "helloworld"
        # Null byte between spaces collapses to a single space
        assert clean_text("hello \x00 world") == "hello world"

    def test_removes_control_characters(self):
        from backend.app.agents.ingestion_agent import clean_text
        # \x01 (SOH) and \x1f (US) should be removed
        result = clean_text("a\x01b\x1fc\nd\te")
        assert "\x01" not in result
        assert "\x1f" not in result
        assert "a" in result and "b" in result and "c" in result
        # \n is preserved
        assert "\n" in result
        # \t is normalized to a space (collapsed by the space/tab rule)
        assert "d e" in result

    def test_unicode_nfc_normalization(self):
        from backend.app.agents.ingestion_agent import clean_text
        import unicodedata
        # NFD form: e + combining acute accent (two code points)
        nfd_text = "e\u0301"
        result = clean_text(nfd_text)
        # Should be NFC: single precomposed é
        assert result == unicodedata.normalize("NFC", nfd_text)
        assert len(result) == 1

    def test_agent_clean_text_delegates(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        assert agent.clean_text("  hello  ") == "hello"
        assert agent.clean_text(None) == ""


# ---------------------------------------------------------------------------
# normalize_medical_text — unit tests (Task 5.4)
# ---------------------------------------------------------------------------

class TestNormalizeMedicalText:
    """Tests for the module-level normalize_medical_text function."""

    def test_none_returns_empty_string(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        assert normalize_medical_text(None) == ""

    def test_empty_string_returns_empty_string(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        assert normalize_medical_text("") == ""

    def test_strips_leading_trailing_whitespace(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        assert normalize_medical_text("  text  ") == "text"

    def test_collapses_multiple_spaces(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        assert normalize_medical_text("a  b   c") == "a b c"

    def test_collapses_excessive_newlines(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        result = normalize_medical_text("A\n\n\n\nB")
        assert "\n\n\n" not in result
        assert "A" in result and "B" in result

    def test_removes_page_number_pattern_page_n_of_m(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Some content\nPage 1 of 5\nMore content"
        result = normalize_medical_text(text)
        assert "Page 1 of 5" not in result
        assert "Some content" in result
        assert "More content" in result

    def test_removes_page_number_pattern_dash_n_dash(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Header\n- 3 -\nBody text"
        result = normalize_medical_text(text)
        assert "- 3 -" not in result
        assert "Body text" in result

    def test_removes_dash_separator_lines(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Section A\n---\nSection B"
        result = normalize_medical_text(text)
        assert "---" not in result
        assert "Section A" in result
        assert "Section B" in result

    def test_removes_underscore_separator_lines(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Title\n___\nContent"
        result = normalize_medical_text(text)
        assert "___" not in result
        assert "Title" in result
        assert "Content" in result

    def test_removes_long_dash_separator(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Before\n----------\nAfter"
        result = normalize_medical_text(text)
        assert "----------" not in result
        assert "Before" in result and "After" in result

    def test_preserves_normal_text(self):
        from backend.app.agents.ingestion_agent import normalize_medical_text
        text = "Patient: John Doe\nDiagnosis: Hypertension\nBP: 140/90 mmHg"
        result = normalize_medical_text(text)
        assert "Patient: John Doe" in result
        assert "Diagnosis: Hypertension" in result
        assert "BP: 140/90 mmHg" in result

    def test_agent_normalize_medical_text_delegates(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        text = "Content\nPage 2 of 10\nMore"
        result = agent.normalize_medical_text(text)
        assert "Page 2 of 10" not in result
        assert "Content" in result

    def test_extract_text_from_pdf_uses_normalization(self, tmp_path):
        """extract_text_from_pdf should apply normalize_medical_text to raw output."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_page = MagicMock()
        # Dirty text: excessive newlines, page number, separator
        mock_page.extract_text.return_value = (
            "Patient data\n\n\n\nPage 1 of 3\n---\nBlood pressure: 120/80"
        )

        mock_pdf = MagicMock()
        mock_pdf.pages = [mock_page]
        mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
        mock_pdf.__exit__ = MagicMock(return_value=False)

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.return_value = mock_pdf

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "\n\n\n" not in result
        assert "Page 1 of 3" not in result
        assert "---" not in result
        assert "Patient data" in result
        assert "Blood pressure: 120/80" in result

    def test_extract_text_from_image_uses_normalization(self, tmp_path):
        """extract_text_from_image should apply normalize_medical_text to OCR output."""
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake png")

        mock_img = MagicMock()
        mock_tess = MagicMock()
        mock_image_cls = MagicMock()
        mock_image_cls.open.return_value = mock_img
        # Dirty OCR output
        mock_tess.image_to_string.return_value = (
            "  Lab Results\n\n\n\nPage 2 of 5\n___\nHemoglobin: 14 g/dL  "
        )

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(png_file))

        assert "\n\n\n" not in result
        assert "Page 2 of 5" not in result
        assert "___" not in result
        assert "Lab Results" in result
        assert "Hemoglobin: 14 g/dL" in result


# ---------------------------------------------------------------------------
# chunk_text — unit tests (Task 5.5)
# ---------------------------------------------------------------------------

class TestChunkText:
    """Tests for the module-level chunk_text function."""

    def test_empty_string_returns_empty_list(self):
        from backend.app.agents.ingestion_agent import chunk_text
        assert chunk_text("") == []

    def test_none_returns_empty_list(self):
        from backend.app.agents.ingestion_agent import chunk_text
        assert chunk_text(None) == []

    def test_whitespace_only_returns_empty_list(self):
        from backend.app.agents.ingestion_agent import chunk_text
        assert chunk_text("   \n\t  ") == []

    def test_short_text_below_min_returns_single_chunk(self):
        """Text with fewer than 200 words returns as a single chunk."""
        from backend.app.agents.ingestion_agent import chunk_text
        text = " ".join(["word"] * 100)
        result = chunk_text(text)
        assert len(result) == 1
        assert result[0] == text

    def test_text_exactly_at_min_returns_single_chunk(self):
        """Text with exactly 200 words returns as a single chunk."""
        from backend.app.agents.ingestion_agent import chunk_text
        text = " ".join(["word"] * 200)
        result = chunk_text(text)
        assert len(result) == 1

    def test_chunk_size_within_200_500_tokens(self):
        """Each chunk must contain between 200 and 500 words."""
        from backend.app.agents.ingestion_agent import chunk_text
        # 1000-word text should produce multiple chunks
        text = " ".join([f"word{i}" for i in range(1000)])
        result = chunk_text(text)
        assert len(result) > 1
        for chunk in result:
            word_count = len(chunk.split())
            assert 200 <= word_count <= 500, (
                f"Chunk has {word_count} words, expected 200-500"
            )

    def test_overlap_between_consecutive_chunks(self):
        """Consecutive chunks share 50 words of overlap."""
        from backend.app.agents.ingestion_agent import chunk_text
        words = [f"w{i}" for i in range(600)]
        text = " ".join(words)
        result = chunk_text(text)
        assert len(result) >= 2

        # The tail of chunk[0] and the head of chunk[1] should share 50 words
        chunk0_words = result[0].split()
        chunk1_words = result[1].split()
        overlap_words = chunk0_words[-50:]
        assert chunk1_words[:50] == overlap_words

    def test_all_words_covered(self):
        """Every word in the original text appears in at least one chunk."""
        from backend.app.agents.ingestion_agent import chunk_text
        words = [f"unique{i}" for i in range(800)]
        text = " ".join(words)
        result = chunk_text(text)
        all_chunk_words = set()
        for chunk in result:
            all_chunk_words.update(chunk.split())
        assert all_chunk_words == set(words)

    def test_returns_list_of_strings(self):
        from backend.app.agents.ingestion_agent import chunk_text
        text = " ".join(["word"] * 500)
        result = chunk_text(text)
        assert isinstance(result, list)
        assert all(isinstance(c, str) for c in result)

    def test_agent_chunk_text_delegates(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        text = " ".join(["word"] * 500)
        result = agent.chunk_text(text)
        assert isinstance(result, list)
        assert len(result) > 0


# ---------------------------------------------------------------------------
# process_document DB persistence — unit tests (Task 5.6)
# ---------------------------------------------------------------------------

class TestProcessDocumentDbPersistence:
    """Tests for IngestionAgent.process_document DB persistence (Task 5.6)."""

    def _make_mock_report(self):
        """Return a mock Report ORM object."""
        report = MagicMock()
        report.extracted_text = None
        report.processing_status = "processing"
        return report

    def _make_mock_db(self, report):
        """Return an async mock DB session that returns the given report."""
        from unittest.mock import AsyncMock

        db = AsyncMock()
        db.get = AsyncMock(return_value=report)
        db.commit = AsyncMock()
        db.rollback = AsyncMock()
        return db

    def _patch_report_model(self, report):
        """Return a context manager that patches the Report model import inside process_document."""
        mock_report_module = MagicMock()
        mock_report_module.Report = MagicMock()
        return patch.dict("sys.modules", {"app.models.report": mock_report_module})

    @pytest.mark.anyio
    async def test_stores_extracted_text_on_success(self, tmp_path):
        """Extracted text is written to report.extracted_text and status set to completed."""
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        report = self._make_mock_report()
        db = self._make_mock_db(report)

        with self._patch_report_model(report), \
             patch.object(agent, "extract_text_from_image", return_value="OCR text"):
            result = await agent.process_document(str(png_file), "00000000-0000-0000-0000-000000000001", "user-1", db=db)

        assert result == "OCR text"
        assert report.extracted_text == "OCR text"
        assert report.processing_status == "completed"
        db.commit.assert_awaited_once()
        db.rollback.assert_not_awaited()

    @pytest.mark.anyio
    async def test_sets_status_failed_on_extraction_error(self, tmp_path):
        """When extraction raises, processing_status is set to failed and exception re-raised."""
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        report = self._make_mock_report()
        db = self._make_mock_db(report)

        with self._patch_report_model(report), \
             patch.object(agent, "extract_text_from_image", side_effect=RuntimeError("OCR failed")):
            with pytest.raises(RuntimeError, match="OCR failed"):
                await agent.process_document(str(png_file), "00000000-0000-0000-0000-000000000002", "user-1", db=db)

        assert report.processing_status == "failed"
        db.commit.assert_awaited_once()

    @pytest.mark.anyio
    async def test_no_db_session_still_returns_text(self, tmp_path):
        """Without a db session, process_document still returns extracted text (backward compat)."""
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR text"):
            result = await agent.process_document(str(png_file), "report-1", "user-1")

        assert result == "OCR text"

    @pytest.mark.anyio
    async def test_stores_pdf_extracted_text(self, tmp_path):
        """PDF extraction result is persisted to the reports table."""
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        report = self._make_mock_report()
        db = self._make_mock_db(report)

        with self._patch_report_model(report), \
             patch.object(agent, "extract_text_from_pdf", return_value="PDF content"):
            result = await agent.process_document(str(pdf_file), "00000000-0000-0000-0000-000000000003", "user-1", db=db)

        assert result == "PDF content"
        assert report.extracted_text == "PDF content"
        assert report.processing_status == "completed"
        db.commit.assert_awaited_once()

    @pytest.mark.anyio
    async def test_report_not_found_skips_persistence(self, tmp_path):
        """When report is not found in DB, no commit is made and text is still returned."""
        from unittest.mock import AsyncMock
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        db = AsyncMock()
        db.get = AsyncMock(return_value=None)  # report not found
        db.commit = AsyncMock()
        db.rollback = AsyncMock()

        with self._patch_report_model(None), \
             patch.object(agent, "extract_text_from_image", return_value="OCR text"):
            result = await agent.process_document(str(png_file), "00000000-0000-0000-0000-000000000004", "user-1", db=db)

        assert result == "OCR text"
        db.commit.assert_not_awaited()

    @pytest.mark.anyio
    async def test_db_error_triggers_rollback(self, tmp_path):
        """A DB commit failure triggers rollback and re-raises the exception."""
        from unittest.mock import AsyncMock
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        report = self._make_mock_report()

        db = AsyncMock()
        db.get = AsyncMock(return_value=report)
        db.commit = AsyncMock(side_effect=Exception("DB commit error"))
        db.rollback = AsyncMock()

        with self._patch_report_model(report), \
             patch.object(agent, "extract_text_from_image", return_value="OCR text"):
            with pytest.raises(Exception, match="DB commit error"):
                await agent.process_document(str(png_file), "00000000-0000-0000-0000-000000000005", "user-1", db=db)

        db.rollback.assert_awaited_once()


# ---------------------------------------------------------------------------
# generate_embeddings — unit tests (Task 6.3)
# ---------------------------------------------------------------------------

class TestGenerateEmbeddings:
    """Tests for IngestionAgent.generate_embeddings (Task 6.3)."""

    def _make_agent_with_mock_model(self):
        """Return an IngestionAgent with a mocked SentenceTransformer model."""
        import numpy as np
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        mock_model = MagicMock()
        # encode returns a 2D numpy array: (n_chunks, 384)
        mock_model.encode = MagicMock(
            side_effect=lambda chunks, **kwargs: np.random.rand(len(chunks), 384).astype("float32")
        )
        agent.embedding_model = mock_model
        return agent, mock_model

    def test_empty_text_returns_empty_list(self):
        agent, _ = self._make_agent_with_mock_model()
        assert agent.generate_embeddings("", "report-1", "user-1") == []

    def test_none_text_returns_empty_list(self):
        agent, _ = self._make_agent_with_mock_model()
        assert agent.generate_embeddings(None, "report-1", "user-1") == []

    def test_whitespace_only_returns_empty_list(self):
        agent, _ = self._make_agent_with_mock_model()
        assert agent.generate_embeddings("   \n\t  ", "report-1", "user-1") == []

    def test_raises_runtime_error_when_model_unavailable(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        agent.embedding_model = None  # simulate unavailable model
        text = " ".join(["word"] * 300)
        with pytest.raises(RuntimeError, match="Sentence Transformer model is not available"):
            agent.generate_embeddings(text, "report-1", "user-1")

    def test_returns_list_of_dicts(self):
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        result = agent.generate_embeddings(text, "report-1", "user-1")
        assert isinstance(result, list)
        assert len(result) > 0
        for item in result:
            assert isinstance(item, dict)

    def test_each_item_has_required_keys(self):
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        result = agent.generate_embeddings(text, "report-1", "user-1")
        required_keys = {"chunk_index", "text_chunk", "report_id", "user_id", "embedding"}
        for item in result:
            assert required_keys.issubset(item.keys()), f"Missing keys in: {item.keys()}"

    def test_chunk_index_is_sequential(self):
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(800)])
        result = agent.generate_embeddings(text, "report-1", "user-1")
        indices = [item["chunk_index"] for item in result]
        assert indices == list(range(len(result)))

    def test_report_id_and_user_id_stored_in_metadata(self):
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        result = agent.generate_embeddings(text, "my-report-uuid", "my-user-uuid")
        for item in result:
            assert item["report_id"] == "my-report-uuid"
            assert item["user_id"] == "my-user-uuid"

    def test_embedding_dimension_is_384(self):
        import numpy as np
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        result = agent.generate_embeddings(text, "report-1", "user-1")
        for item in result:
            assert isinstance(item["embedding"], np.ndarray)
            assert item["embedding"].shape == (384,)

    def test_text_chunk_matches_chunked_text(self):
        """text_chunk in each result should match what chunk_text produces."""
        agent, mock_model = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        expected_chunks = agent.chunk_text(text)
        result = agent.generate_embeddings(text, "report-1", "user-1")
        assert len(result) == len(expected_chunks)
        for item, expected_chunk in zip(result, expected_chunks):
            assert item["text_chunk"] == expected_chunk

    def test_encode_called_with_all_chunks(self):
        agent, mock_model = self._make_agent_with_mock_model()
        text = " ".join([f"word{i}" for i in range(600)])
        expected_chunks = agent.chunk_text(text)
        agent.generate_embeddings(text, "report-1", "user-1")
        mock_model.encode.assert_called_once()
        call_args = mock_model.encode.call_args
        assert call_args[0][0] == expected_chunks

    def test_short_text_single_chunk_single_embedding(self):
        """Text shorter than min_chunk_size produces exactly one embedding."""
        import numpy as np
        agent, _ = self._make_agent_with_mock_model()
        text = " ".join(["word"] * 100)  # below 200-word minimum
        result = agent.generate_embeddings(text, "report-1", "user-1")
        assert len(result) == 1
        assert result[0]["chunk_index"] == 0
        assert result[0]["embedding"].shape == (384,)

    def test_encode_error_propagates(self):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        mock_model = MagicMock()
        mock_model.encode.side_effect = RuntimeError("encode failed")
        agent.embedding_model = mock_model
        text = " ".join([f"word{i}" for i in range(300)])
        with pytest.raises(RuntimeError, match="encode failed"):
            agent.generate_embeddings(text, "report-1", "user-1")
