"""
Unit tests for authentication endpoints: POST /auth/signup and POST /auth/login
"""
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.auth import signup, login
from app.schemas.auth import UserRegisterRequest, LoginRequest
from app.core.security import get_password_hash, verify_password, create_access_token
from app.config import settings
from jose import jwt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db_no_existing_user():
    """Mock DB that returns None for the duplicate-email check, then supports add/commit/refresh."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()

    # db.refresh sets user.id so the response can include it
    async def _refresh(user):
        user.id = uuid.uuid4()

    db.refresh = AsyncMock(side_effect=_refresh)
    return db


def _make_db_existing_user(user=None):
    """Mock DB that returns an existing user on the first execute (duplicate-email check)."""
    existing = user or MagicMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = existing

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    return db


def _make_user(user_id=None, email="test@example.com", role="Patient", password="password123"):
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.email = email
    user.role = role
    user.password_hash = get_password_hash(password)
    return user


def _make_db_for_login(user):
    """Mock DB that returns `user` (or None) for the login query."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    return db


# ---------------------------------------------------------------------------
# Signup tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_signup_patient_success():
    """Successful registration with valid Patient data returns message and user_id."""
    body = UserRegisterRequest(
        name="Alice",
        email="alice@example.com",
        password="securepass",
        role="Patient",
    )
    db = _make_db_no_existing_user()

    response = await signup(body, db)

    assert response.message == "User registered successfully"
    assert isinstance(response.user_id, uuid.UUID)


@pytest.mark.asyncio
async def test_signup_doctor_success():
    """Successful registration with Doctor role returns message and user_id."""
    body = UserRegisterRequest(
        name="Dr. Bob",
        email="bob@example.com",
        password="securepass",
        role="Doctor",
    )
    db = _make_db_no_existing_user()

    response = await signup(body, db)

    assert response.message == "User registered successfully"
    assert isinstance(response.user_id, uuid.UUID)


@pytest.mark.asyncio
async def test_signup_duplicate_email_raises_400():
    """Duplicate email raises HTTPException with status 400."""
    body = UserRegisterRequest(
        name="Alice",
        email="alice@example.com",
        password="securepass",
        role="Patient",
    )
    db = _make_db_existing_user()

    with pytest.raises(HTTPException) as exc_info:
        await signup(body, db)

    assert exc_info.value.status_code == 400
    assert "already registered" in exc_info.value.detail.lower()


def test_signup_invalid_role_raises_validation_error():
    """Invalid role (not Patient/Doctor) raises Pydantic ValidationError."""
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            name="Alice",
            email="alice@example.com",
            password="securepass",
            role="Admin",  # invalid
        )


def test_signup_short_password_raises_validation_error():
    """Password shorter than 8 characters raises Pydantic ValidationError."""
    with pytest.raises(ValidationError):
        UserRegisterRequest(
            name="Alice",
            email="alice@example.com",
            password="short",  # < 8 chars
            role="Patient",
        )


@pytest.mark.asyncio
async def test_signup_password_is_hashed():
    """Password is hashed before storage — not stored as plaintext."""
    plain_password = "securepass"
    body = UserRegisterRequest(
        name="Alice",
        email="alice@example.com",
        password=plain_password,
        role="Patient",
    )
    db = _make_db_no_existing_user()

    # Capture the User object passed to db.add
    captured_user = {}

    def _capture_add(user):
        captured_user["user"] = user

    db.add = MagicMock(side_effect=_capture_add)

    await signup(body, db)

    user = captured_user["user"]
    # password_hash must not equal the plaintext
    assert user.password_hash != plain_password
    # and must verify correctly with bcrypt
    assert verify_password(plain_password, user.password_hash)


# ---------------------------------------------------------------------------
# Login tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_login_valid_credentials_returns_token():
    """Valid credentials return TokenResponse with access_token, token_type, user_id, role."""
    plain_password = "securepass"
    user = _make_user(password=plain_password)
    db = _make_db_for_login(user)

    body = LoginRequest(email=user.email, password=plain_password)
    response = await login(body, db)

    assert response.access_token
    assert response.token_type == "bearer"
    assert response.user_id == user.id
    assert response.role == user.role


@pytest.mark.asyncio
async def test_login_jwt_contains_correct_claims():
    """JWT token contains correct sub (user_id) and role claims."""
    plain_password = "securepass"
    user = _make_user(password=plain_password)
    db = _make_db_for_login(user)

    body = LoginRequest(email=user.email, password=plain_password)
    response = await login(body, db)

    payload = jwt.decode(
        response.access_token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    assert payload["sub"] == str(user.id)
    assert payload["role"] == user.role


@pytest.mark.asyncio
async def test_login_wrong_password_raises_401():
    """Wrong password raises HTTPException with status 401."""
    user = _make_user(password="correctpass")
    db = _make_db_for_login(user)

    body = LoginRequest(email=user.email, password="wrongpassword")

    with pytest.raises(HTTPException) as exc_info:
        await login(body, db)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_email_raises_401():
    """Non-existent email raises HTTPException with status 401."""
    db = _make_db_for_login(user=None)

    body = LoginRequest(email="nobody@example.com", password="somepassword")

    with pytest.raises(HTTPException) as exc_info:
        await login(body, db)

    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_login_same_error_for_wrong_password_and_missing_user():
    """Wrong password and non-existent user return the same error (prevents user enumeration)."""
    # Wrong password case
    user = _make_user(password="correctpass")
    db_wrong_pw = _make_db_for_login(user)
    body_wrong_pw = LoginRequest(email=user.email, password="wrongpassword")

    with pytest.raises(HTTPException) as exc_wrong_pw:
        await login(body_wrong_pw, db_wrong_pw)

    # Non-existent user case
    db_no_user = _make_db_for_login(user=None)
    body_no_user = LoginRequest(email="nobody@example.com", password="somepassword")

    with pytest.raises(HTTPException) as exc_no_user:
        await login(body_no_user, db_no_user)

    # Both must return the same status code and detail message
    assert exc_wrong_pw.value.status_code == exc_no_user.value.status_code
    assert exc_wrong_pw.value.detail == exc_no_user.value.detail
