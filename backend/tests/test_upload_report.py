"""
Unit tests for POST /reports/upload-report endpoint (Task 4.2 / 4.3)
Requirement 4: Medical Report Upload
  AC 4.1 - Accept PDF, JPG, PNG, DICOM
  AC 4.6 - Reject unsupported formats with a format error
"""
import io
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import create_access_token, get_current_user
from app.core.database import get_db
from app.core.storage import get_storage_service


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(user_id: uuid.UUID | None = None, role: str = "Patient"):
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.role = role
    return user


def _auth_headers(user_id: uuid.UUID) -> dict:
    token = create_access_token({"sub": str(user_id), "role": "Patient"})
    return {"Authorization": f"Bearer {token}"}


def _make_db():
    """Return a mock async DB session."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, "id", uuid.uuid4()))
    db.rollback = AsyncMock()
    db.close = AsyncMock()
    return db


def _make_storage(s3_key: str = "users/abc/uuid/report.pdf"):
    storage = AsyncMock()
    storage.upload_file = AsyncMock(return_value=s3_key)
    return storage


def _upload(client, headers, filename="report.pdf", content_type="application/pdf",
            content=b"%PDF-1.4 test", report_type=None):
    data = {}
    if report_type:
        data["report_type"] = report_type
    return client.post(
        "/reports/upload-report",
        headers=headers,
        files={"file": (filename, io.BytesIO(content), content_type)},
        data=data,
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    """TestClient with clean dependency overrides."""
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    # Clean up overrides after each test
    app.dependency_overrides.clear()


@pytest.fixture
def authed_client():
    """TestClient with a pre-authenticated user and mocked DB/storage."""
    user = _make_user()
    db = _make_db()
    storage = _make_storage()

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_storage_service] = lambda: storage

    with TestClient(app, raise_server_exceptions=False) as c:
        c._test_user = user
        c._test_storage = storage
        yield c

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------

class TestUploadReportAuth:
    def test_missing_token_returns_401(self, client):
        resp = client.post(
            "/reports/upload-report",
            files={"file": ("report.pdf", io.BytesIO(b"data"), "application/pdf")},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_invalid_token_returns_401(self, client):
        resp = client.post(
            "/reports/upload-report",
            headers={"Authorization": "Bearer bad.token.here"},
            files={"file": ("report.pdf", io.BytesIO(b"data"), "application/pdf")},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ---------------------------------------------------------------------------
# File type validation tests (AC 4.1, AC 4.6)
# ---------------------------------------------------------------------------

class TestUploadReportFileTypeValidation:
    """Tests for file type validation - Requirement 4 AC 4.1 and AC 4.6."""

    def _setup_overrides(self):
        user = _make_user()
        db = _make_db()
        storage = _make_storage()
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage
        return user

    def test_unsupported_format_returns_400(self):
        """AC 4.6: Unsupported format must return 400 with a format error."""
        user = self._setup_overrides()
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "Unsupported file format" in resp.json()["detail"]

    def test_txt_file_rejected(self):
        """Plain text files must be rejected."""
        user = self._setup_overrides()
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("notes.txt", io.BytesIO(b"some text"), "text/plain")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_zip_file_rejected(self):
        """ZIP files must be rejected."""
        user = self._setup_overrides()
        zip_magic = b"PK\x03\x04" + b"\x00" * 20
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("archive.zip", io.BytesIO(zip_magic), "application/zip")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_pdf_with_wrong_magic_bytes_rejected(self):
        """A .pdf file with non-PDF content must be rejected (magic-byte check)."""
        user = self._setup_overrides()
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                # Extension and MIME say PDF but content is garbage
                files={"file": ("fake.pdf", io.BytesIO(b"not a pdf at all"), "application/pdf")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "does not match" in resp.json()["detail"]

    def test_jpg_with_wrong_magic_bytes_rejected(self):
        """A .jpg file with non-JPEG content must be rejected."""
        user = self._setup_overrides()
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("fake.jpg", io.BytesIO(b"not jpeg"), "image/jpeg")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_error_message_mentions_allowed_formats(self):
        """Error message must mention allowed formats (AC 4.6)."""
        user = self._setup_overrides()
        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("doc.docx", io.BytesIO(b"PK\x03\x04"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        detail = resp.json()["detail"]
        # Must mention at least one allowed format
        assert any(fmt in detail for fmt in ("PDF", "JPG", "PNG", "DICOM"))


# ---------------------------------------------------------------------------
# Validation tests (size)
# ---------------------------------------------------------------------------

class TestUploadReportValidation:
    def test_file_too_large_returns_413(self):
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        big_content = b"%PDF-1.4 " + b"x" * (51 * 1024 * 1024)  # 51 MB > default 50 MB limit

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.post(
                "/reports/upload-report",
                headers=_auth_headers(user.id),
                files={"file": ("big.pdf", io.BytesIO(big_content), "application/pdf")},
            )

        app.dependency_overrides.clear()
        assert resp.status_code in (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            413,
        )


# ---------------------------------------------------------------------------
# Success tests (AC 4.1 - all accepted formats)
# ---------------------------------------------------------------------------

class TestUploadReportSuccess:
    def test_pdf_upload_returns_202(self):
        """AC 4.1: PDF files must be accepted."""
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id))

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED
        body = resp.json()
        assert body["status"] == "processing"
        assert body["message"] == "Report uploaded successfully"
        assert "report_id" in body

    def test_jpg_upload_accepted(self):
        """AC 4.1: JPEG files must be accepted."""
        user = _make_user()
        db = _make_db()
        storage = _make_storage("users/abc/uuid/scan.jpg")

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id), filename="scan.jpg",
                           content_type="image/jpeg", content=b"\xff\xd8\xff\xe0test")

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_jpeg_extension_accepted(self):
        """AC 4.1: .jpeg extension must also be accepted."""
        user = _make_user()
        db = _make_db()
        storage = _make_storage("users/abc/uuid/scan.jpeg")

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id), filename="scan.jpeg",
                           content_type="image/jpeg", content=b"\xff\xd8\xff\xe0test")

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_png_upload_accepted(self):
        """AC 4.1: PNG files must be accepted."""
        user = _make_user()
        db = _make_db()
        storage = _make_storage("users/abc/uuid/xray.png")

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id), filename="xray.png",
                           content_type="image/png", content=b"\x89PNG\r\n\x1a\ntest")

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_dicom_upload_accepted(self):
        """AC 4.1: DICOM files must be accepted."""
        user = _make_user()
        db = _make_db()
        storage = _make_storage("users/abc/uuid/scan.dcm")

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        # DICOM magic: 128-byte preamble followed by "DICM"
        dicom_content = b"\x00" * 128 + b"DICM" + b"\x00" * 100

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id), filename="scan.dcm",
                           content_type="application/dicom", content=dicom_content)

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_report_type_is_accepted(self):
        user = _make_user()
        db = _make_db()
        storage = _make_storage()

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id), report_type="blood_test")

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_202_ACCEPTED

    def test_s3_failure_returns_500(self):
        from app.core.storage import StorageUploadError
        user = _make_user()
        db = _make_db()
        storage = AsyncMock()
        storage.upload_file = AsyncMock(side_effect=StorageUploadError("S3 down"))

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = _upload(client, _auth_headers(user.id))

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR


# ---------------------------------------------------------------------------
# Secure S3 storage tests (Task 4.5 / Requirements 16.2, 16.3, 16.6)
# ---------------------------------------------------------------------------

class TestSecureS3Storage:
    """
    Tests verifying secure S3 storage behaviour:
    - Unique paths per upload (Requirement 16.3)
    - AES-256 encryption parameter passed to S3 (Requirement 16.2)
    - Direct S3 URLs never returned (Requirement 16.6)
    """

    def test_unique_paths_for_different_uploads(self):
        """
        Requirement 16.3: Two uploads for the same user must produce different S3 keys.
        """
        from app.core.storage import S3StorageService
        service = S3StorageService()
        user_id = str(uuid.uuid4())
        key1 = service._build_s3_key(user_id, "report.pdf")
        key2 = service._build_s3_key(user_id, "report.pdf")
        assert key1 != key2, "Each upload must generate a unique S3 key"

    def test_s3_key_contains_user_id(self):
        """S3 key must be scoped to the user to support access control."""
        from app.core.storage import S3StorageService
        service = S3StorageService()
        user_id = str(uuid.uuid4())
        key = service._build_s3_key(user_id, "report.pdf")
        assert user_id in key, "S3 key must contain the user_id"

    def test_encryption_parameter_passed_to_s3(self):
        """
        Requirement 16.2: upload_file must call put_object with
        ServerSideEncryption='AES256'.
        """
        from unittest.mock import patch, MagicMock
        from app.core.storage import S3StorageService, get_s3_client

        service = S3StorageService()
        mock_client = MagicMock()
        mock_client.put_object = MagicMock()

        with patch("app.core.storage.get_s3_client", return_value=mock_client):
            import asyncio
            asyncio.get_event_loop().run_until_complete(
                service.upload_file(
                    file_content=b"%PDF-1.4 test",
                    filename="report.pdf",
                    user_id=str(uuid.uuid4()),
                    content_type="application/pdf",
                )
            )

        call_kwargs = mock_client.put_object.call_args.kwargs
        assert call_kwargs.get("ServerSideEncryption") == "AES256", (
            "S3 put_object must be called with ServerSideEncryption='AES256'"
        )

    def test_upload_returns_s3_key_not_direct_url(self):
        """
        Requirement 16.6: upload_file must return an S3 key (path),
        never a direct https:// S3 URL.
        """
        from unittest.mock import patch, MagicMock
        from app.core.storage import S3StorageService

        service = S3StorageService()
        mock_client = MagicMock()
        mock_client.put_object = MagicMock()

        with patch("app.core.storage.get_s3_client", return_value=mock_client):
            import asyncio
            result = asyncio.get_event_loop().run_until_complete(
                service.upload_file(
                    file_content=b"%PDF-1.4 test",
                    filename="report.pdf",
                    user_id=str(uuid.uuid4()),
                    content_type="application/pdf",
                )
            )

        assert not result.startswith("https://"), (
            "upload_file must return an S3 key, not a direct URL"
        )
        assert not result.startswith("http://"), (
            "upload_file must return an S3 key, not a direct URL"
        )
        # Should look like a path
        assert "/" in result


# ---------------------------------------------------------------------------
# Signed URL tests (Task 4.6 / Requirements 16.5, 16.6)
# ---------------------------------------------------------------------------

class TestSignedURLAccess:
    """
    Tests verifying that GET /reports/{report_id} and GET /reports/ return
    signed URLs for file access and never expose raw S3 keys.

    Validates: Requirements 16.5, 16.6
    """

    def _make_report(self, user_id: uuid.UUID, report_id: uuid.UUID | None = None):
        """Return a mock Report ORM object."""
        report = MagicMock()
        report.id = report_id or uuid.uuid4()
        report.user_id = user_id
        report.file_path = f"users/{user_id}/uuid/report.pdf"
        report.upload_date = None
        report.report_type = "blood_test"
        report.summary = None
        report.processing_status = "done"
        report.extracted_text = None
        return report

    def _make_db_with_report(self, report):
        """Return a mock DB that returns *report* on scalar_one_or_none."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.rollback = AsyncMock()
        db.close = AsyncMock()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = report
        db.execute = AsyncMock(return_value=mock_result)
        return db

    def test_get_report_includes_file_url(self):
        """
        GET /reports/{id} must include a 'file_url' field in the response.
        Validates: Requirement 16.5
        """
        user = _make_user()
        report = self._make_report(user.id)
        db = self._make_db_with_report(report)

        signed_url = "https://s3.amazonaws.com/bucket/key?X-Amz-Signature=abc"
        storage = AsyncMock()
        storage.generate_signed_url = AsyncMock(return_value=signed_url)

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.get(
                f"/reports/{report.id}",
                headers=_auth_headers(user.id),
            )

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_200_OK
        body = resp.json()
        assert "file_url" in body
        assert body["file_url"] == signed_url

    def test_get_report_file_url_is_signed_not_raw_s3_key(self):
        """
        Requirement 16.6: The file_url must be a presigned URL, not the raw S3 key.
        """
        user = _make_user()
        report = self._make_report(user.id)
        db = self._make_db_with_report(report)

        signed_url = "https://s3.amazonaws.com/bucket/key?X-Amz-Signature=abc"
        storage = AsyncMock()
        storage.generate_signed_url = AsyncMock(return_value=signed_url)

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.get(
                f"/reports/{report.id}",
                headers=_auth_headers(user.id),
            )

        app.dependency_overrides.clear()
        body = resp.json()
        # Must not expose the raw S3 key
        assert body["file_url"] != report.file_path
        # Must be a proper URL
        assert body["file_url"].startswith("https://")

    def test_get_report_file_url_null_on_storage_error(self):
        """
        If signed URL generation fails, file_url must be null (not raise 500).
        """
        from app.core.storage import StorageURLError

        user = _make_user()
        report = self._make_report(user.id)
        db = self._make_db_with_report(report)

        storage = AsyncMock()
        storage.generate_signed_url = AsyncMock(side_effect=StorageURLError("presign failed"))

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.get(
                f"/reports/{report.id}",
                headers=_auth_headers(user.id),
            )

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["file_url"] is None

    def test_list_reports_includes_file_url_per_report(self):
        """
        GET /reports/ must include a 'file_url' field for each report.
        Validates: Requirement 16.5
        """
        user = _make_user()
        report = self._make_report(user.id)

        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.rollback = AsyncMock()
        db.close = AsyncMock()

        # First execute call returns reports list, second returns count
        reports_result = MagicMock()
        reports_result.scalars.return_value.all.return_value = [report]
        count_result = MagicMock()
        count_result.scalar_one.return_value = 1
        db.execute = AsyncMock(side_effect=[reports_result, count_result])

        signed_url = "https://s3.amazonaws.com/bucket/key?X-Amz-Signature=xyz"
        storage = AsyncMock()
        storage.generate_signed_url = AsyncMock(return_value=signed_url)

        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_storage_service] = lambda: storage

        with TestClient(app, raise_server_exceptions=False) as client:
            resp = client.get("/reports/", headers=_auth_headers(user.id))

        app.dependency_overrides.clear()
        assert resp.status_code == status.HTTP_200_OK
        body = resp.json()
        assert len(body["reports"]) == 1
        assert "file_url" in body["reports"][0]
        assert body["reports"][0]["file_url"] == signed_url
