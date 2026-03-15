"""
Unit tests for file upload and validation.

Covers:
- validate_file_type: MIME type, extension, and magic-byte checks (Req 4 AC 4.1, 4.6)
- validate_file_size: size limit enforcement (Req 4 AC 4.2, 4.7)
- upload_report endpoint: format rejection, size rejection, S3 failure, success (Req 4)
- get_report endpoint: ownership enforcement (Req 17.2)
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.reports import upload_report, get_report
from app.core.file_validation import (
    validate_file_type,
    validate_file_size,
    is_allowed_extension,
    is_allowed_mime_type,
)
from app.core.storage import StorageUploadError


# ---------------------------------------------------------------------------
# Magic-byte fixtures
# ---------------------------------------------------------------------------

PDF_MAGIC = b"%PDF-1.4 fake pdf content"
JPEG_MAGIC = b"\xff\xd8\xff\xe0" + b"\x00" * 100
PNG_MAGIC = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
DICOM_MAGIC = b"\x00" * 128 + b"DICM" + b"\x00" * 100
INVALID_MAGIC = b"NOTAVALIDFILE" + b"\x00" * 100


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_upload_file(content: bytes, filename: str, content_type: str):
    """Build a mock UploadFile."""
    f = MagicMock()
    f.filename = filename
    f.content_type = content_type
    f.read = AsyncMock(return_value=content)
    return f


def _make_user(user_id=None):
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.role = "Patient"
    return user


def _make_db():
    """Mock DB that supports add/commit/refresh."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    async def _refresh(obj):
        obj.id = uuid.uuid4()

    db.refresh = AsyncMock(side_effect=_refresh)
    return db


def _make_storage(s3_key="users/u/uuid/file.pdf"):
    storage = AsyncMock()
    storage.upload_file = AsyncMock(return_value=s3_key)
    storage.generate_signed_url = AsyncMock(return_value="https://s3.example.com/signed")
    return storage


# ===========================================================================
# validate_file_type tests
# ===========================================================================

class TestValidateFileType:
    def test_valid_pdf_by_magic_and_mime(self):
        result = validate_file_type(PDF_MAGIC, "report.pdf", "application/pdf")
        assert result.valid is True
        assert result.error is None

    def test_valid_jpeg_by_magic_and_mime(self):
        result = validate_file_type(JPEG_MAGIC, "scan.jpg", "image/jpeg")
        assert result.valid is True

    def test_valid_png_by_magic_and_mime(self):
        result = validate_file_type(PNG_MAGIC, "xray.png", "image/png")
        assert result.valid is True

    def test_valid_dicom_by_magic_and_mime(self):
        result = validate_file_type(DICOM_MAGIC, "mri.dcm", "application/dicom")
        assert result.valid is True

    def test_valid_jpeg_extension_alias(self):
        """Both .jpg and .jpeg extensions should be accepted."""
        result = validate_file_type(JPEG_MAGIC, "scan.jpeg", "image/jpeg")
        assert result.valid is True

    def test_invalid_mime_and_extension_rejected(self):
        """Unsupported MIME type and extension returns error."""
        result = validate_file_type(INVALID_MAGIC, "doc.txt", "text/plain")
        assert result.valid is False
        assert result.error is not None
        assert "Unsupported file format" in result.error

    def test_invalid_magic_bytes_rejected(self):
        """Valid MIME/extension but wrong magic bytes returns error."""
        result = validate_file_type(INVALID_MAGIC, "report.pdf", "application/pdf")
        assert result.valid is False
        assert "does not match" in result.error

    def test_empty_content_rejected(self):
        """Empty file content fails magic-byte check."""
        result = validate_file_type(b"", "report.pdf", "application/pdf")
        assert result.valid is False

    def test_extension_accepted_when_mime_unknown(self):
        """File with valid extension but empty MIME type is accepted if magic bytes match."""
        result = validate_file_type(PDF_MAGIC, "report.pdf", "")
        assert result.valid is True

    def test_mime_accepted_when_extension_missing(self):
        """File with valid MIME but no extension is accepted if magic bytes match."""
        result = validate_file_type(PDF_MAGIC, "report", "application/pdf")
        assert result.valid is True

    def test_executable_file_rejected(self):
        """EXE magic bytes with PDF extension are rejected."""
        exe_content = b"MZ\x90\x00" + b"\x00" * 100  # PE/EXE magic
        result = validate_file_type(exe_content, "malware.pdf", "application/pdf")
        assert result.valid is False

    def test_error_message_lists_allowed_formats(self):
        """Error message mentions allowed formats."""
        result = validate_file_type(INVALID_MAGIC, "file.exe", "application/x-msdownload")
        assert "PDF" in result.error
        assert "JPG" in result.error or "JPEG" in result.error or "PNG" in result.error


# ===========================================================================
# validate_file_size tests
# ===========================================================================

class TestValidateFileSize:
    def test_file_within_limit_is_valid(self):
        content = b"x" * (10 * 1024 * 1024)  # 10 MB
        result = validate_file_size(content, 50 * 1024 * 1024)
        assert result.valid is True
        assert result.error is None

    def test_file_exactly_at_limit_is_valid(self):
        max_bytes = 50 * 1024 * 1024
        content = b"x" * max_bytes
        result = validate_file_size(content, max_bytes)
        assert result.valid is True

    def test_file_exceeding_limit_is_invalid(self):
        max_bytes = 50 * 1024 * 1024
        content = b"x" * (max_bytes + 1)
        result = validate_file_size(content, max_bytes)
        assert result.valid is False
        assert result.error is not None

    def test_error_message_includes_size_info(self):
        max_bytes = 50 * 1024 * 1024
        content = b"x" * (max_bytes + 1024 * 1024)
        result = validate_file_size(content, max_bytes)
        assert "50" in result.error  # max size mentioned
        assert "MB" in result.error

    def test_empty_file_is_valid(self):
        result = validate_file_size(b"", 50 * 1024 * 1024)
        assert result.valid is True

    def test_one_byte_file_is_valid(self):
        result = validate_file_size(b"x", 50 * 1024 * 1024)
        assert result.valid is True


# ===========================================================================
# is_allowed_extension / is_allowed_mime_type helpers
# ===========================================================================

class TestAllowListHelpers:
    @pytest.mark.parametrize("ext", [".pdf", ".jpg", ".jpeg", ".png", ".dcm"])
    def test_allowed_extensions(self, ext):
        assert is_allowed_extension(f"file{ext}") is True

    @pytest.mark.parametrize("ext", [".txt", ".exe", ".docx", ".zip", ".mp4"])
    def test_disallowed_extensions(self, ext):
        assert is_allowed_extension(f"file{ext}") is False

    @pytest.mark.parametrize("mime", [
        "application/pdf", "image/jpeg", "image/png", "application/dicom"
    ])
    def test_allowed_mime_types(self, mime):
        assert is_allowed_mime_type(mime) is True

    @pytest.mark.parametrize("mime", [
        "text/plain", "application/octet-stream", "video/mp4", "application/zip"
    ])
    def test_disallowed_mime_types(self, mime):
        assert is_allowed_mime_type(mime) is False


# ===========================================================================
# upload_report endpoint tests
# ===========================================================================

class TestUploadReportEndpoint:
    @pytest.mark.asyncio
    async def test_upload_valid_pdf_returns_202(self):
        """Valid PDF upload returns report_id, status=processing, success message."""
        file = _make_upload_file(PDF_MAGIC, "report.pdf", "application/pdf")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        response = await upload_report(
            file=file,
            report_type="blood_test",
            current_user=user,
            db=db,
            storage=storage,
            request=None,
        )

        assert "report_id" in response
        assert response["status"] == "processing"
        assert "successfully" in response["message"].lower()

    @pytest.mark.asyncio
    async def test_upload_valid_jpeg_returns_202(self):
        file = _make_upload_file(JPEG_MAGIC, "scan.jpg", "image/jpeg")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        response = await upload_report(
            file=file, report_type=None, current_user=user,
            db=db, storage=storage, request=None,
        )
        assert response["status"] == "processing"

    @pytest.mark.asyncio
    async def test_upload_valid_png_returns_202(self):
        file = _make_upload_file(PNG_MAGIC, "xray.png", "image/png")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        response = await upload_report(
            file=file, report_type=None, current_user=user,
            db=db, storage=storage, request=None,
        )
        assert response["status"] == "processing"

    @pytest.mark.asyncio
    async def test_upload_valid_dicom_returns_202(self):
        file = _make_upload_file(DICOM_MAGIC, "mri.dcm", "application/dicom")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        response = await upload_report(
            file=file, report_type=None, current_user=user,
            db=db, storage=storage, request=None,
        )
        assert response["status"] == "processing"

    @pytest.mark.asyncio
    async def test_unsupported_format_raises_400(self):
        """Unsupported file format raises HTTP 400 (AC 4.6)."""
        file = _make_upload_file(INVALID_MAGIC, "doc.txt", "text/plain")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        with pytest.raises(HTTPException) as exc_info:
            await upload_report(
                file=file, report_type=None, current_user=user,
                db=db, storage=storage, request=None,
            )

        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_oversized_file_raises_413(self):
        """File exceeding size limit raises HTTP 413 (AC 4.7)."""
        # Patch settings to use a tiny limit so we don't allocate huge buffers
        oversized = PDF_MAGIC + b"x" * 100
        with patch("app.api.reports.settings") as mock_settings:
            mock_settings.get_max_file_size_bytes.return_value = 10  # 10 bytes limit

            file = _make_upload_file(oversized, "big.pdf", "application/pdf")
            user = _make_user()
            db = _make_db()
            storage = _make_storage()

            with pytest.raises(HTTPException) as exc_info:
                await upload_report(
                    file=file, report_type=None, current_user=user,
                    db=db, storage=storage, request=None,
                )

        assert exc_info.value.status_code == 413

    @pytest.mark.asyncio
    async def test_s3_upload_failure_raises_500(self):
        """S3 upload failure raises HTTP 500."""
        file = _make_upload_file(PDF_MAGIC, "report.pdf", "application/pdf")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()
        storage.upload_file = AsyncMock(side_effect=StorageUploadError("S3 down"))

        with pytest.raises(HTTPException) as exc_info:
            await upload_report(
                file=file, report_type=None, current_user=user,
                db=db, storage=storage, request=None,
            )

        assert exc_info.value.status_code == 500

    @pytest.mark.asyncio
    async def test_upload_creates_db_record_linked_to_user(self):
        """Successful upload adds a Report record with the correct user_id."""
        from app.models.report import Report as ReportModel

        file = _make_upload_file(PDF_MAGIC, "report.pdf", "application/pdf")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        added_objects = []

        def _capture_add(obj):
            added_objects.append(obj)

        db.add = MagicMock(side_effect=_capture_add)

        await upload_report(
            file=file, report_type="imaging", current_user=user,
            db=db, storage=storage, request=None,
        )

        # Find the Report object among all db.add calls
        reports = [o for o in added_objects if isinstance(o, ReportModel)]
        assert len(reports) == 1
        assert reports[0].user_id == user.id
        assert reports[0].processing_status == "processing"

    @pytest.mark.asyncio
    async def test_upload_stores_s3_key_in_db(self):
        """The S3 key returned by storage is saved in the report record."""
        from app.models.report import Report as ReportModel

        expected_key = "users/u/abc/123_report.pdf"
        file = _make_upload_file(PDF_MAGIC, "report.pdf", "application/pdf")
        user = _make_user()
        db = _make_db()
        storage = _make_storage(s3_key=expected_key)

        added_objects = []

        def _capture_add(obj):
            added_objects.append(obj)

        db.add = MagicMock(side_effect=_capture_add)

        await upload_report(
            file=file, report_type=None, current_user=user,
            db=db, storage=storage, request=None,
        )

        reports = [o for o in added_objects if isinstance(o, ReportModel)]
        assert len(reports) == 1
        assert reports[0].file_path == expected_key

    @pytest.mark.asyncio
    async def test_format_rejection_does_not_call_s3(self):
        """S3 upload is never called when file format is invalid."""
        file = _make_upload_file(INVALID_MAGIC, "bad.exe", "application/x-msdownload")
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        with pytest.raises(HTTPException):
            await upload_report(
                file=file, report_type=None, current_user=user,
                db=db, storage=storage, request=None,
            )

        storage.upload_file.assert_not_called()

    @pytest.mark.asyncio
    async def test_size_rejection_does_not_call_s3(self):
        """S3 upload is never called when file is oversized."""
        oversized = PDF_MAGIC + b"x" * 100
        with patch("app.api.reports.settings") as mock_settings:
            mock_settings.get_max_file_size_bytes.return_value = 10

            file = _make_upload_file(oversized, "big.pdf", "application/pdf")
            user = _make_user()
            db = _make_db()
            storage = _make_storage()

            with pytest.raises(HTTPException):
                await upload_report(
                    file=file, report_type=None, current_user=user,
                    db=db, storage=storage, request=None,
                )

        storage.upload_file.assert_not_called()


# ===========================================================================
# get_report endpoint tests (ownership enforcement)
# ===========================================================================

class TestGetReportEndpoint:
    def _make_report(self, owner_id=None):
        report = MagicMock()
        report.id = uuid.uuid4()
        report.user_id = owner_id or uuid.uuid4()
        report.upload_date = None
        report.report_type = "blood_test"
        report.summary = None
        report.processing_status = "completed"
        report.extracted_text = "some text"
        report.file_path = "users/u/uuid/file.pdf"
        return report

    def _make_db_with_report(self, report):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = report
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        db.add = MagicMock()
        db.commit = AsyncMock()
        return db

    @pytest.mark.asyncio
    async def test_owner_can_access_own_report(self):
        """Report owner gets the report data with a signed URL."""
        user = _make_user()
        report = self._make_report(owner_id=user.id)
        db = self._make_db_with_report(report)
        storage = _make_storage()

        response = await get_report(
            report_id=report.id,
            current_user=user,
            db=db,
            storage=storage,
            request=None,
        )

        assert str(response["report_id"]) == str(report.id)
        assert response["processing_status"] == "completed"

    @pytest.mark.asyncio
    async def test_non_owner_access_raises_403(self):
        """Accessing another user's report raises HTTP 403 (Req 17.2)."""
        owner = _make_user()
        attacker = _make_user()  # different user_id
        report = self._make_report(owner_id=owner.id)
        db = self._make_db_with_report(report)
        storage = _make_storage()

        with pytest.raises(HTTPException) as exc_info:
            await get_report(
                report_id=report.id,
                current_user=attacker,
                db=db,
                storage=storage,
                request=None,
            )

        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_missing_report_raises_404(self):
        """Non-existent report_id raises HTTP 404."""
        user = _make_user()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        storage = _make_storage()

        with pytest.raises(HTTPException) as exc_info:
            await get_report(
                report_id=uuid.uuid4(),
                current_user=user,
                db=db,
                storage=storage,
                request=None,
            )

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_signed_url_included_in_response(self):
        """Response includes a signed URL for secure file access (Req 16.5, 16.6)."""
        user = _make_user()
        report = self._make_report(owner_id=user.id)
        db = self._make_db_with_report(report)
        storage = _make_storage()

        response = await get_report(
            report_id=report.id,
            current_user=user,
            db=db,
            storage=storage,
            request=None,
        )

        assert response["file_url"] == "https://s3.example.com/signed"
        storage.generate_signed_url.assert_called_once_with(report.file_path)
