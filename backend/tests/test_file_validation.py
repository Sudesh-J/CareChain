"""
Unit tests for app.core.file_validation module (Task 4.3)
Requirement 4 AC 4.1 - Accept PDF, JPG, PNG, DICOM
Requirement 4 AC 4.6 - Reject unsupported formats with an error
Requirement 4 AC 4.2 - Validate file size before processing
Requirement 4 AC 4.7 - Reject oversized files with a size error
"""
import pytest
from app.core.file_validation import (
    validate_file_size,
    validate_file_type,
    is_allowed_extension,
    is_allowed_mime_type,
    _extract_extension,
    _magic_bytes_match,
)

# ---------------------------------------------------------------------------
# Magic-byte samples
# ---------------------------------------------------------------------------

PDF_BYTES = b"%PDF-1.4 sample content"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF"
PNG_BYTES = b"\x89PNG\r\n\x1a\nsome data"
DICOM_BYTES = b"\x00" * 128 + b"DICM" + b"\x00" * 50
GARBAGE_BYTES = b"this is not a medical file"


# ---------------------------------------------------------------------------
# _extract_extension
# ---------------------------------------------------------------------------

class TestExtractExtension:
    def test_pdf(self):
        assert _extract_extension("report.pdf") == ".pdf"

    def test_jpg(self):
        assert _extract_extension("scan.jpg") == ".jpg"

    def test_jpeg(self):
        assert _extract_extension("scan.JPEG") == ".jpeg"

    def test_dcm(self):
        assert _extract_extension("image.DCM") == ".dcm"

    def test_no_extension(self):
        assert _extract_extension("noextension") == ""

    def test_empty_string(self):
        assert _extract_extension("") == ""

    def test_multiple_dots(self):
        assert _extract_extension("my.report.final.pdf") == ".pdf"


# ---------------------------------------------------------------------------
# _magic_bytes_match
# ---------------------------------------------------------------------------

class TestMagicBytesMatch:
    def test_pdf_magic(self):
        assert _magic_bytes_match(PDF_BYTES) is True

    def test_jpeg_magic(self):
        assert _magic_bytes_match(JPEG_BYTES) is True

    def test_png_magic(self):
        assert _magic_bytes_match(PNG_BYTES) is True

    def test_dicom_magic(self):
        assert _magic_bytes_match(DICOM_BYTES) is True

    def test_garbage_no_match(self):
        assert _magic_bytes_match(GARBAGE_BYTES) is False

    def test_empty_bytes_no_match(self):
        assert _magic_bytes_match(b"") is False

    def test_truncated_dicom_no_match(self):
        # Only 100 bytes - not enough to reach DICOM preamble at offset 128
        assert _magic_bytes_match(b"\x00" * 100) is False


# ---------------------------------------------------------------------------
# is_allowed_extension / is_allowed_mime_type
# ---------------------------------------------------------------------------

class TestAllowLists:
    @pytest.mark.parametrize("ext", [".pdf", ".jpg", ".jpeg", ".png", ".dcm"])
    def test_allowed_extensions(self, ext):
        assert is_allowed_extension(f"file{ext}") is True

    @pytest.mark.parametrize("ext", [".exe", ".txt", ".docx", ".zip", ".mp4"])
    def test_disallowed_extensions(self, ext):
        assert is_allowed_extension(f"file{ext}") is False

    @pytest.mark.parametrize("mime", [
        "application/pdf", "image/jpeg", "image/png", "application/dicom"
    ])
    def test_allowed_mime_types(self, mime):
        assert is_allowed_mime_type(mime) is True

    @pytest.mark.parametrize("mime", [
        "application/octet-stream", "text/plain", "application/zip", "video/mp4"
    ])
    def test_disallowed_mime_types(self, mime):
        assert is_allowed_mime_type(mime) is False


# ---------------------------------------------------------------------------
# validate_file_type - valid files
# ---------------------------------------------------------------------------

class TestValidateFileTypeAccepted:
    def test_valid_pdf(self):
        result = validate_file_type(PDF_BYTES, "report.pdf", "application/pdf")
        assert result.valid is True
        assert result.error is None

    def test_valid_jpeg(self):
        result = validate_file_type(JPEG_BYTES, "scan.jpg", "image/jpeg")
        assert result.valid is True

    def test_valid_jpeg_extension(self):
        result = validate_file_type(JPEG_BYTES, "scan.jpeg", "image/jpeg")
        assert result.valid is True

    def test_valid_png(self):
        result = validate_file_type(PNG_BYTES, "xray.png", "image/png")
        assert result.valid is True

    def test_valid_dicom(self):
        result = validate_file_type(DICOM_BYTES, "scan.dcm", "application/dicom")
        assert result.valid is True

    def test_valid_pdf_with_uppercase_extension(self):
        result = validate_file_type(PDF_BYTES, "REPORT.PDF", "application/pdf")
        assert result.valid is True


# ---------------------------------------------------------------------------
# validate_file_type - rejected files
# ---------------------------------------------------------------------------

class TestValidateFileTypeRejected:
    def test_unsupported_mime_and_extension(self):
        result = validate_file_type(b"MZ\x90\x00", "malware.exe", "application/octet-stream")
        assert result.valid is False
        assert result.error is not None
        assert "Unsupported file format" in result.error

    def test_allowed_mime_but_wrong_magic_bytes(self):
        """Content-type spoofing: MIME says PDF but bytes are garbage."""
        result = validate_file_type(GARBAGE_BYTES, "fake.pdf", "application/pdf")
        assert result.valid is False
        assert "does not match" in result.error

    def test_allowed_extension_but_wrong_magic_bytes(self):
        """Extension says JPEG but content is garbage."""
        result = validate_file_type(GARBAGE_BYTES, "fake.jpg", "image/jpeg")
        assert result.valid is False

    def test_txt_file_rejected(self):
        result = validate_file_type(b"hello world", "notes.txt", "text/plain")
        assert result.valid is False

    def test_zip_file_rejected(self):
        zip_magic = b"PK\x03\x04" + b"\x00" * 20
        result = validate_file_type(zip_magic, "archive.zip", "application/zip")
        assert result.valid is False

    def test_empty_content_rejected(self):
        result = validate_file_type(b"", "empty.pdf", "application/pdf")
        assert result.valid is False

    def test_error_message_mentions_allowed_formats(self):
        result = validate_file_type(b"garbage", "doc.docx", "application/vnd.openxmlformats")
        assert result.valid is False
        assert any(fmt in result.error for fmt in ("PDF", "JPG", "PNG", "DICOM"))


# ---------------------------------------------------------------------------
# validate_file_size
# ---------------------------------------------------------------------------

class TestValidateFileSize:
    def test_empty_file_accepted(self):
        result = validate_file_size(b"", max_size_bytes=1024)
        assert result.valid is True
        assert result.error is None

    def test_file_exactly_at_limit_accepted(self):
        content = b"x" * 100
        result = validate_file_size(content, max_size_bytes=100)
        assert result.valid is True

    def test_file_one_byte_over_limit_rejected(self):
        content = b"x" * 101
        result = validate_file_size(content, max_size_bytes=100)
        assert result.valid is False
        assert result.error is not None

    def test_error_message_mentions_max_size_in_mb(self):
        max_bytes = 50 * 1024 * 1024  # 50 MB
        content = b"x" * (max_bytes + 1)
        result = validate_file_size(content, max_size_bytes=max_bytes)
        assert result.valid is False
        assert "50" in result.error
        assert "MB" in result.error

    def test_error_message_mentions_actual_size(self):
        max_bytes = 1 * 1024 * 1024  # 1 MB
        content = b"x" * (2 * 1024 * 1024)  # 2 MB
        result = validate_file_size(content, max_size_bytes=max_bytes)
        assert result.valid is False
        assert "2.00 MB" in result.error

    def test_zero_max_size_rejects_nonempty_file(self):
        result = validate_file_size(b"a", max_size_bytes=0)
        assert result.valid is False

    def test_zero_max_size_accepts_empty_file(self):
        result = validate_file_size(b"", max_size_bytes=0)
        assert result.valid is True
