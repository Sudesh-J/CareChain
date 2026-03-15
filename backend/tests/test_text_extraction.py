"""
Unit tests for text extraction — PDF (pdfplumber) and OCR (Tesseract).

Covers Requirements 5.1–5.6, 21.1–21.4, 24.2 (round-trip accuracy).
Complements test_ingestion_agent_ocr.py with additional scenarios:
  - Multi-page PDF concatenation and ordering
  - OCR language configuration propagation
  - Round-trip content accuracy (>95% word preservation)
  - process_document file-type routing (PDF vs image vs unknown)
  - Extraction error logging and graceful error handling
  - Text normalization applied to both PDF and OCR outputs
"""
import pytest
from unittest.mock import patch, MagicMock, call


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pdf_mock(pages_text: list):
    """Build a mock pdfplumber PDF context manager with given per-page text."""
    mock_pages = []
    for text in pages_text:
        page = MagicMock()
        page.extract_text.return_value = text
        mock_pages.append(page)

    mock_pdf = MagicMock()
    mock_pdf.pages = mock_pages
    mock_pdf.__enter__ = MagicMock(return_value=mock_pdf)
    mock_pdf.__exit__ = MagicMock(return_value=False)

    mock_pdfplumber = MagicMock()
    mock_pdfplumber.open.return_value = mock_pdf
    return mock_pdfplumber


def _make_ocr_mock(ocr_text: str):
    """Build mock pytesseract + PIL.Image returning the given OCR text."""
    mock_tess = MagicMock()
    mock_tess.image_to_string.return_value = ocr_text
    mock_tess.TesseractNotFoundError = type("TesseractNotFoundError", (Exception,), {})

    mock_image_cls = MagicMock()
    mock_image_cls.open.return_value = MagicMock()
    return mock_tess, mock_image_cls


# ===========================================================================
# PDF extraction — multi-page and content ordering (Req 5.1, 21.2)
# ===========================================================================

class TestPdfMultiPageExtraction:
    """Verify multi-page PDF text is concatenated in page order."""

    def test_three_page_pdf_text_concatenated(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock([
            "Page one content",
            "Page two content",
            "Page three content",
        ])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "Page one content" in result
        assert "Page two content" in result
        assert "Page three content" in result

    def test_page_order_preserved(self, tmp_path):
        """Content from earlier pages must appear before later pages."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["FIRST_MARKER", "SECOND_MARKER"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert result.index("FIRST_MARKER") < result.index("SECOND_MARKER")

    def test_mixed_pages_some_none(self, tmp_path):
        """Pages returning None (image-only) are skipped; text pages are included."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock([None, "Text page content", None])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "Text page content" in result

    def test_all_none_pages_returns_empty(self, tmp_path):
        """All-image PDF (no selectable text on any page) returns empty string."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock([None, None])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert result == ""

    def test_single_page_pdf(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["Only page content"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert result == "Only page content"

    def test_pdfplumber_open_called_with_correct_path(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["content"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            module.extract_text_from_pdf(str(pdf_file))

        mock_pdfplumber.open.assert_called_once_with(str(pdf_file))


# ===========================================================================
# OCR language configuration (Req 5.1)
# ===========================================================================

class TestOcrLanguageConfiguration:
    """Verify OCR language is correctly propagated to pytesseract."""

    def test_default_language_is_eng(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock("text")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            module.extract_text_from_image(str(png_file))

        call_kwargs = mock_tess.image_to_string.call_args
        config_str = call_kwargs[1].get("config", call_kwargs[0][1] if len(call_kwargs[0]) > 1 else "")
        assert "-l eng" in config_str

    def test_custom_language_propagated(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock("texte")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            module.extract_text_from_image(str(png_file), language="fra")

        call_kwargs = mock_tess.image_to_string.call_args
        config_str = call_kwargs[1].get("config", call_kwargs[0][1] if len(call_kwargs[0]) > 1 else "")
        assert "-l fra" in config_str

    def test_agent_ocr_language_used_in_extraction(self, tmp_path):
        """IngestionAgent passes its ocr_language to extract_text_from_image."""
        import backend.app.agents.ingestion_agent as module
        from backend.app.agents.ingestion_agent import IngestionAgent

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        agent = IngestionAgent(ocr_language="deu")

        mock_tess, mock_image_cls = _make_ocr_mock("text")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            agent.extract_text_from_image(str(png_file))

        call_kwargs = mock_tess.image_to_string.call_args
        config_str = call_kwargs[1].get("config", call_kwargs[0][1] if len(call_kwargs[0]) > 1 else "")
        assert "-l deu" in config_str

    def test_psm3_config_used(self, tmp_path):
        """PSM 3 (fully automatic page segmentation) is used for medical documents."""
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock("text")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            module.extract_text_from_image(str(png_file))

        call_kwargs = mock_tess.image_to_string.call_args
        config_str = call_kwargs[1].get("config", call_kwargs[0][1] if len(call_kwargs[0]) > 1 else "")
        assert "--psm 3" in config_str


# ===========================================================================
# Round-trip content accuracy (Req 24.2 — >95% word preservation)
# ===========================================================================

class TestRoundTripContentAccuracy:
    """
    Verify that text extraction preserves >95% of original content words.
    Simulates the round-trip: known text → mock extraction → accuracy check.
    """

    def _word_accuracy(self, original: str, extracted: str) -> float:
        """Return fraction of original words present in extracted text."""
        orig_words = set(original.lower().split())
        if not orig_words:
            return 1.0
        extracted_lower = extracted.lower()
        preserved = sum(1 for w in orig_words if w in extracted_lower)
        return preserved / len(orig_words)

    def test_pdf_round_trip_accuracy_above_95_percent(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        original_text = (
            "Patient Name: John Doe\n"
            "Date of Birth: 1985-03-15\n"
            "Test: Complete Blood Count\n"
            "Hemoglobin: 14.2 g/dL\n"
            "White Blood Cells: 7500 cells/mcL\n"
            "Platelets: 250000 cells/mcL\n"
            "Doctor: Dr. Smith\n"
            "Hospital: City Medical Center\n"
            "Date: 2024-01-20\n"
        )

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock([original_text])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        accuracy = self._word_accuracy(original_text, result)
        assert accuracy >= 0.95, f"PDF round-trip accuracy {accuracy:.2%} < 95%"

    def test_ocr_round_trip_accuracy_above_95_percent(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        original_text = (
            "Lab Report\n"
            "Patient: Jane Smith\n"
            "Glucose: 95 mg/dL\n"
            "Cholesterol: 180 mg/dL\n"
            "Triglycerides: 120 mg/dL\n"
            "Date: 2024-02-10\n"
        )

        png_file = tmp_path / "lab.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock(original_text)

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(png_file))

        accuracy = self._word_accuracy(original_text, result)
        assert accuracy >= 0.95, f"OCR round-trip accuracy {accuracy:.2%} < 95%"

    def test_pdf_medical_report_key_fields_preserved(self, tmp_path):
        """Critical medical fields (dates, test names, values) must survive extraction."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock([
            "MRI Brain Report\nDate: 2024-03-01\nFindings: No acute abnormality\nRadiologist: Dr. Jones"
        ])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "MRI Brain Report" in result
        assert "2024-03-01" in result
        assert "No acute abnormality" in result
        assert "Dr. Jones" in result


# ===========================================================================
# process_document file-type routing (Req 21.1, 21.2, 21.3)
# ===========================================================================

class TestProcessDocumentRouting:
    """Verify process_document routes to the correct extractor by file type."""

    @pytest.mark.anyio
    async def test_jpg_routes_to_ocr(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        jpg_file = tmp_path / "scan.jpg"
        jpg_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR") as mock_ocr, \
             patch.object(agent, "extract_text_from_pdf") as mock_pdf:
            await agent.process_document(str(jpg_file), "r1", "u1")

        mock_ocr.assert_called_once_with(str(jpg_file))
        mock_pdf.assert_not_called()

    @pytest.mark.anyio
    async def test_jpeg_routes_to_ocr(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        jpeg_file = tmp_path / "scan.jpeg"
        jpeg_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR") as mock_ocr, \
             patch.object(agent, "extract_text_from_pdf") as mock_pdf:
            await agent.process_document(str(jpeg_file), "r1", "u1")

        mock_ocr.assert_called_once()
        mock_pdf.assert_not_called()

    @pytest.mark.anyio
    async def test_png_routes_to_ocr(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", return_value="OCR") as mock_ocr, \
             patch.object(agent, "extract_text_from_pdf") as mock_pdf:
            await agent.process_document(str(png_file), "r1", "u1")

        mock_ocr.assert_called_once()
        mock_pdf.assert_not_called()

    @pytest.mark.anyio
    async def test_pdf_routes_to_pdfplumber(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF")

        with patch.object(agent, "extract_text_from_pdf", return_value="PDF text") as mock_pdf, \
             patch.object(agent, "extract_text_from_image") as mock_ocr:
            await agent.process_document(str(pdf_file), "r1", "u1")

        mock_pdf.assert_called_once_with(str(pdf_file))
        mock_ocr.assert_not_called()

    @pytest.mark.anyio
    async def test_unknown_extension_returns_none(self, tmp_path):
        """DICOM and other unhandled types return None without calling extractors."""
        from backend.app.agents.ingestion_agent import IngestionAgent
        agent = IngestionAgent()
        dcm_file = tmp_path / "mri.dcm"
        dcm_file.write_bytes(b"DICM")

        with patch.object(agent, "extract_text_from_image") as mock_ocr, \
             patch.object(agent, "extract_text_from_pdf") as mock_pdf:
            result = await agent.process_document(str(dcm_file), "r1", "u1")

        assert result is None
        mock_ocr.assert_not_called()
        mock_pdf.assert_not_called()


# ===========================================================================
# Extraction error handling and logging (Req 5.5, 5.6)
# ===========================================================================

class TestExtractionErrorHandling:
    """Verify graceful error handling and logging on extraction failures."""

    @pytest.mark.anyio
    async def test_ocr_error_sets_status_failed_and_reraises(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        from unittest.mock import AsyncMock

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        report = MagicMock()
        report.processing_status = "processing"
        db = AsyncMock()
        db.get = AsyncMock(return_value=report)
        db.commit = AsyncMock()
        db.rollback = AsyncMock()

        with patch.dict("sys.modules", {"app.models.report": MagicMock(Report=MagicMock())}), \
             patch.object(agent, "extract_text_from_image", side_effect=RuntimeError("OCR failed")):
            with pytest.raises(RuntimeError, match="OCR failed"):
                await agent.process_document(
                    str(png_file), "00000000-0000-0000-0000-000000000010", "u1", db=db
                )

        assert report.processing_status == "failed"

    @pytest.mark.anyio
    async def test_pdf_error_sets_status_failed_and_reraises(self, tmp_path):
        from backend.app.agents.ingestion_agent import IngestionAgent
        from unittest.mock import AsyncMock

        agent = IngestionAgent()
        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF")

        report = MagicMock()
        report.processing_status = "processing"
        db = AsyncMock()
        db.get = AsyncMock(return_value=report)
        db.commit = AsyncMock()
        db.rollback = AsyncMock()

        with patch.dict("sys.modules", {"app.models.report": MagicMock(Report=MagicMock())}), \
             patch.object(agent, "extract_text_from_pdf", side_effect=Exception("corrupt PDF")):
            with pytest.raises(Exception, match="corrupt PDF"):
                await agent.process_document(
                    str(pdf_file), "00000000-0000-0000-0000-000000000011", "u1", db=db
                )

        assert report.processing_status == "failed"

    @pytest.mark.anyio
    async def test_extraction_error_logged(self, tmp_path):
        """Extraction errors are logged before re-raising."""
        import backend.app.agents.ingestion_agent as module
        from backend.app.agents.ingestion_agent import IngestionAgent
        from unittest.mock import AsyncMock

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(module.logger, "error") as mock_log, \
             patch.object(agent, "extract_text_from_image", side_effect=RuntimeError("OCR error")):
            with pytest.raises(RuntimeError):
                await agent.process_document(str(png_file), "r1", "u1")

        mock_log.assert_called()
        log_msg = str(mock_log.call_args)
        assert "r1" in log_msg or "OCR error" in log_msg

    def test_pdf_extraction_exception_logged(self, tmp_path):
        """extract_text_from_pdf logs errors before re-raising."""
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "corrupt.pdf"
        pdf_file.write_bytes(b"not a pdf")

        mock_pdfplumber = MagicMock()
        mock_pdfplumber.open.side_effect = ValueError("bad PDF structure")

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True), \
             patch.object(module.logger, "error") as mock_log:
            with pytest.raises(ValueError):
                module.extract_text_from_pdf(str(pdf_file))

        mock_log.assert_called()

    @pytest.mark.anyio
    async def test_no_db_extraction_error_still_reraises(self, tmp_path):
        """Without a DB session, extraction errors still propagate to the caller."""
        from backend.app.agents.ingestion_agent import IngestionAgent

        agent = IngestionAgent()
        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        with patch.object(agent, "extract_text_from_image", side_effect=RuntimeError("no OCR")):
            with pytest.raises(RuntimeError, match="no OCR"):
                await agent.process_document(str(png_file), "r1", "u1")


# ===========================================================================
# Text normalization applied to extraction outputs (Req 5.3, 5.4)
# ===========================================================================

class TestNormalizationAppliedToExtractions:
    """Verify both PDF and OCR outputs are cleaned and normalized."""

    def test_pdf_strips_page_headers(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["Content\nPage 1 of 4\nMore content"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "Page 1 of 4" not in result
        assert "Content" in result
        assert "More content" in result

    def test_pdf_collapses_multiple_spaces(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["Blood  pressure:   120/80"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "Blood pressure: 120/80" in result

    def test_ocr_strips_separator_lines(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock("Header\n___\nBody text")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(png_file))

        assert "___" not in result
        assert "Header" in result
        assert "Body text" in result

    def test_ocr_strips_leading_trailing_whitespace(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        png_file = tmp_path / "scan.png"
        png_file.write_bytes(b"fake")

        mock_tess, mock_image_cls = _make_ocr_mock("   Lab result   ")

        with patch.object(module, "OCR_AVAILABLE", True), \
             patch.object(module, "pytesseract", mock_tess, create=True), \
             patch.object(module, "Image", mock_image_cls, create=True):
            result = module.extract_text_from_image(str(png_file))

        assert result == "Lab result"

    def test_pdf_removes_null_bytes(self, tmp_path):
        import backend.app.agents.ingestion_agent as module

        pdf_file = tmp_path / "report.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        mock_pdfplumber = _make_pdf_mock(["data\x00value"])

        with patch.object(module, "PDF_AVAILABLE", True), \
             patch.object(module, "pdfplumber", mock_pdfplumber, create=True):
            result = module.extract_text_from_pdf(str(pdf_file))

        assert "\x00" not in result
        assert "data" in result
        assert "value" in result
