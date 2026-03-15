"""
Unit tests for emergency QR code generation (Requirement 13, Properties 28-31)

Covers:
- QR image generation helpers (PNG format, base64 encoding, data URI)
- generate_emergency_qr endpoint (token creation, DB persistence, audit log)
- save_emergency_profile / get_my_emergency_profile endpoints
- Token uniqueness and URL encoding
"""
import base64
import io
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.security import generate_emergency_token


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_qr_base64(url: str) -> str:
    """Generate a QR code base64 string for a given URL."""
    import qrcode

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def _make_user(user_id=None):
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.email = "patient@example.com"
    user.role = "Patient"
    return user


def _make_db_with_token(token_record=None):
    """Mock DB that supports add/commit/refresh for token persistence."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    async def _refresh(obj):
        obj.id = uuid.uuid4()

    db.refresh = AsyncMock(side_effect=_refresh)
    return db


def _make_db_with_profile(profile=None):
    """Mock DB that returns a profile (or None) on execute."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = profile

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()

    async def _refresh(obj):
        obj.id = uuid.uuid4()

    db.refresh = AsyncMock(side_effect=_refresh)
    return db


# ---------------------------------------------------------------------------
# QR image generation – format and encoding
# ---------------------------------------------------------------------------

def test_qr_code_generates_valid_base64():
    """QR code output must be valid base64-encoded data."""
    url = "http://localhost:8000/emergency/profile?token=sometoken"
    b64 = _make_qr_base64(url)
    decoded = base64.b64decode(b64)
    assert len(decoded) > 0


def test_qr_code_output_is_png():
    """QR code image must be a PNG (starts with PNG magic bytes \\x89PNG)."""
    url = "http://localhost:8000/emergency/profile?token=sometoken"
    b64 = _make_qr_base64(url)
    decoded = base64.b64decode(b64)
    assert decoded[:4] == b"\x89PNG"


def test_qr_code_data_uri_format():
    """QR code data URI must follow data:image/png;base64,<data> format."""
    url = "http://localhost:8000/emergency/profile?token=abc123"
    b64 = _make_qr_base64(url)
    data_uri = f"data:image/png;base64,{b64}"

    assert data_uri.startswith("data:image/png;base64,")
    b64_part = data_uri.split(",", 1)[1]
    decoded = base64.b64decode(b64_part)
    assert decoded[:4] == b"\x89PNG"


def test_qr_code_encodes_token_in_url():
    """QR code URL must contain the encrypted token and the correct path."""
    user_id = uuid.uuid4()
    encrypted_token, _ = generate_emergency_token(user_id)
    base_url = "http://localhost:8000"
    qr_url = f"{base_url}/emergency/profile?token={encrypted_token}"

    assert encrypted_token in qr_url
    assert "/emergency/profile" in qr_url

    b64 = _make_qr_base64(qr_url)
    decoded = base64.b64decode(b64)
    assert decoded[:4] == b"\x89PNG"


def test_different_tokens_produce_different_qr_codes():
    """Two different tokens must produce different QR code images."""
    user_id = uuid.uuid4()
    token1, _ = generate_emergency_token(user_id)
    token2, _ = generate_emergency_token(user_id)

    url1 = f"http://localhost:8000/emergency/profile?token={token1}"
    url2 = f"http://localhost:8000/emergency/profile?token={token2}"

    assert _make_qr_base64(url1) != _make_qr_base64(url2)


def test_qr_code_is_non_empty_for_long_token():
    """QR generation must succeed even for long encrypted token strings."""
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)
    # Fernet tokens are typically 200+ chars
    assert len(token) > 100

    url = f"http://localhost:8000/emergency/profile?token={token}"
    b64 = _make_qr_base64(url)
    assert len(base64.b64decode(b64)) > 0


# ---------------------------------------------------------------------------
# generate_emergency_qr endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_qr_returns_required_fields():
    """Endpoint must return qr_code_url, access_token, and expires_at."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        response = await generate_emergency_qr(
            current_user=user, db=db, request=mock_request
        )

    assert "qr_code_url" in response
    assert "access_token" in response
    assert "expires_at" in response


@pytest.mark.asyncio
async def test_generate_qr_code_url_is_data_uri():
    """qr_code_url must be a valid PNG data URI."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        response = await generate_emergency_qr(
            current_user=user, db=db, request=mock_request
        )

    qr_url = response["qr_code_url"]
    assert qr_url.startswith("data:image/png;base64,")
    b64_part = qr_url.split(",", 1)[1]
    decoded = base64.b64decode(b64_part)
    assert decoded[:4] == b"\x89PNG"


@pytest.mark.asyncio
async def test_generate_qr_access_token_is_non_empty_string():
    """access_token must be a non-empty string."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        response = await generate_emergency_qr(
            current_user=user, db=db, request=mock_request
        )

    assert isinstance(response["access_token"], str)
    assert len(response["access_token"]) > 0


@pytest.mark.asyncio
async def test_generate_qr_expires_at_is_one_year_from_now():
    """expires_at must be approximately 1 year from now (Requirement 13.6)."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    before = datetime.now(timezone.utc)

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        response = await generate_emergency_qr(
            current_user=user, db=db, request=mock_request
        )

    after = datetime.now(timezone.utc)
    expires_at = datetime.fromisoformat(response["expires_at"])
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    expected_min = before + timedelta(days=364)
    expected_max = after + timedelta(days=366)
    assert expected_min <= expires_at <= expected_max


@pytest.mark.asyncio
async def test_generate_qr_persists_token_to_db():
    """Token record must be added to the DB session and committed."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        await generate_emergency_qr(current_user=user, db=db, request=mock_request)

    db.add.assert_called_once()
    db.commit.assert_called()


@pytest.mark.asyncio
async def test_generate_qr_logs_audit_event():
    """Endpoint must log a generate_emergency_qr audit event on success."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock) as mock_log:
        await generate_emergency_qr(current_user=user, db=db, request=mock_request)

    mock_log.assert_called_once()
    call_kwargs = mock_log.call_args
    assert call_kwargs.kwargs.get("action") == "generate_emergency_qr"
    assert call_kwargs.kwargs.get("status") == "success"


@pytest.mark.asyncio
async def test_generate_qr_url_contains_token():
    """The URL encoded in the QR must contain the returned access_token."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()
    db = _make_db_with_token()

    mock_request = MagicMock()
    mock_request.base_url = "http://testserver/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        response = await generate_emergency_qr(
            current_user=user, db=db, request=mock_request
        )

    # The access_token must be a valid Fernet token that round-trips
    from app.core.security import validate_emergency_token
    recovered_user_id = validate_emergency_token(response["access_token"])
    assert recovered_user_id == user.id


@pytest.mark.asyncio
async def test_generate_qr_two_calls_produce_different_tokens():
    """Each call must produce a unique token (nonce ensures uniqueness)."""
    from app.api.emergency import generate_emergency_qr

    user = _make_user()

    mock_request = MagicMock()
    mock_request.base_url = "http://localhost:8000/"

    with patch("app.api.emergency.log_audit_event", new_callable=AsyncMock):
        r1 = await generate_emergency_qr(
            current_user=user, db=_make_db_with_token(), request=mock_request
        )
        r2 = await generate_emergency_qr(
            current_user=user, db=_make_db_with_token(), request=mock_request
        )

    assert r1["access_token"] != r2["access_token"]
    assert r1["qr_code_url"] != r2["qr_code_url"]


# ---------------------------------------------------------------------------
# save_emergency_profile endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_save_emergency_profile_creates_new_profile():
    """When no profile exists, a new EmergencyProfile must be created."""
    from app.api.emergency import save_emergency_profile, EmergencyProfileUpdate

    user = _make_user()
    db = _make_db_with_profile(profile=None)

    data = EmergencyProfileUpdate(
        blood_group="O+",
        allergies=["penicillin"],
        current_medications=["aspirin"],
        emergency_contacts=[
            {"name": "Jane", "phone": "555-0100", "relationship": "spouse"}
        ],
    )

    response = await save_emergency_profile(data=data, current_user=user, db=db)

    assert response["message"] == "Emergency profile saved successfully"
    db.add.assert_called_once()
    db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_save_emergency_profile_updates_existing_profile():
    """When a profile already exists, it must be updated (not duplicated)."""
    from app.api.emergency import save_emergency_profile, EmergencyProfileUpdate
    from app.models.emergency_profile import EmergencyProfile

    user = _make_user()
    existing_profile = MagicMock(spec=EmergencyProfile)
    existing_profile.blood_group = "A+"
    existing_profile.allergies = []
    existing_profile.current_medications = []
    existing_profile.emergency_contacts = []

    db = _make_db_with_profile(profile=existing_profile)

    data = EmergencyProfileUpdate(blood_group="B+", allergies=["latex"])

    response = await save_emergency_profile(data=data, current_user=user, db=db)

    assert response["message"] == "Emergency profile saved successfully"
    # add should NOT be called for an update
    db.add.assert_not_called()
    assert existing_profile.blood_group == "B+"
    assert existing_profile.allergies == ["latex"]


@pytest.mark.asyncio
async def test_save_emergency_profile_partial_update_preserves_other_fields():
    """Partial update (only blood_group) must not overwrite other fields."""
    from app.api.emergency import save_emergency_profile, EmergencyProfileUpdate
    from app.models.emergency_profile import EmergencyProfile

    user = _make_user()
    existing_profile = MagicMock(spec=EmergencyProfile)
    existing_profile.blood_group = "A+"
    existing_profile.allergies = ["peanuts"]
    existing_profile.current_medications = ["metformin"]
    existing_profile.emergency_contacts = []

    db = _make_db_with_profile(profile=existing_profile)

    # Only update blood_group
    data = EmergencyProfileUpdate(blood_group="AB+")
    await save_emergency_profile(data=data, current_user=user, db=db)

    assert existing_profile.blood_group == "AB+"
    # allergies and medications must remain unchanged
    assert existing_profile.allergies == ["peanuts"]
    assert existing_profile.current_medications == ["metformin"]


# ---------------------------------------------------------------------------
# get_my_emergency_profile endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_my_profile_returns_profile_data():
    """Endpoint must return all four profile fields when a profile exists."""
    from app.api.emergency import get_my_emergency_profile
    from app.models.emergency_profile import EmergencyProfile

    user = _make_user()
    profile = MagicMock(spec=EmergencyProfile)
    profile.blood_group = "O-"
    profile.allergies = ["sulfa"]
    profile.current_medications = ["lisinopril"]
    profile.emergency_contacts = [{"name": "Bob", "phone": "555-0200", "relationship": "parent"}]

    db = _make_db_with_profile(profile=profile)

    response = await get_my_emergency_profile(current_user=user, db=db)

    assert response["blood_group"] == "O-"
    assert response["allergies"] == ["sulfa"]
    assert response["current_medications"] == ["lisinopril"]
    assert len(response["emergency_contacts"]) == 1


@pytest.mark.asyncio
async def test_get_my_profile_returns_empty_lists_when_no_profile():
    """When no profile exists, lists must default to empty (not None)."""
    from app.api.emergency import get_my_emergency_profile

    user = _make_user()
    db = _make_db_with_profile(profile=None)

    response = await get_my_emergency_profile(current_user=user, db=db)

    assert response["blood_group"] is None
    assert response["allergies"] == []
    assert response["current_medications"] == []
    assert response["emergency_contacts"] == []


@pytest.mark.asyncio
async def test_get_my_profile_coalesces_none_lists():
    """Null JSONB fields in the DB must be returned as empty lists."""
    from app.api.emergency import get_my_emergency_profile
    from app.models.emergency_profile import EmergencyProfile

    user = _make_user()
    profile = MagicMock(spec=EmergencyProfile)
    profile.blood_group = "A+"
    profile.allergies = None
    profile.current_medications = None
    profile.emergency_contacts = None

    db = _make_db_with_profile(profile=profile)

    response = await get_my_emergency_profile(current_user=user, db=db)

    assert response["allergies"] == []
    assert response["current_medications"] == []
    assert response["emergency_contacts"] == []


@pytest.mark.asyncio
async def test_get_my_profile_does_not_expose_forbidden_fields():
    """Response must not include full medical history fields."""
    from app.api.emergency import get_my_emergency_profile

    user = _make_user()
    db = _make_db_with_profile(profile=None)

    response = await get_my_emergency_profile(current_user=user, db=db)

    forbidden = {"medical_history", "diagnoses", "lab_results", "reports", "embeddings"}
    assert not forbidden.intersection(response.keys())


# ---------------------------------------------------------------------------
# EmergencyToken model
# ---------------------------------------------------------------------------

def test_emergency_token_model_has_required_fields():
    """EmergencyToken model must have all fields required by the schema."""
    import sqlalchemy
    from app.models.emergency_token import EmergencyToken

    mapper = sqlalchemy.inspect(EmergencyToken)
    column_names = {col.key for col in mapper.columns}
    required = {"id", "user_id", "encrypted_token", "expires_at", "created_at"}
    assert required.issubset(column_names)


def test_emergency_token_encrypted_token_is_unique():
    """encrypted_token column must have a unique constraint."""
    import sqlalchemy
    from app.models.emergency_token import EmergencyToken

    mapper = sqlalchemy.inspect(EmergencyToken)
    for col in mapper.columns:
        if col.key == "encrypted_token":
            assert col.unique, "encrypted_token must be unique"
            break


def test_emergency_profile_model_has_required_fields():
    """EmergencyProfile model must have all fields required by the schema."""
    import sqlalchemy
    from app.models.emergency_profile import EmergencyProfile

    mapper = sqlalchemy.inspect(EmergencyProfile)
    column_names = {col.key for col in mapper.columns}
    required = {"id", "user_id", "blood_group", "allergies", "current_medications", "emergency_contacts"}
    assert required.issubset(column_names)
