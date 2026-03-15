"""
Unit tests for JWT authentication middleware / get_current_user dependency
(Requirements 2, 3 - Property 6)
"""
import uuid
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.security import create_access_token, get_current_user


def _make_credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _make_db(user=None):
    """Return a mock async DB session that returns `user` on scalar_one_or_none."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    return db


def _make_user(user_id: uuid.UUID | None = None, role: str = "Patient"):
    user = MagicMock()
    user.id = user_id or uuid.uuid4()
    user.role = role
    return user


# ---------------------------------------------------------------------------
# Valid token tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_valid_token_returns_user():
    user_id = uuid.uuid4()
    user = _make_user(user_id)
    token = create_access_token({"sub": str(user_id), "role": "Patient"})
    db = _make_db(user)

    result = await get_current_user(_make_credentials(token), db)
    assert result is user


@pytest.mark.asyncio
async def test_valid_token_doctor_role():
    user_id = uuid.uuid4()
    user = _make_user(user_id, role="Doctor")
    token = create_access_token({"sub": str(user_id), "role": "Doctor"})
    db = _make_db(user)

    result = await get_current_user(_make_credentials(token), db)
    assert result.role == "Doctor"


# ---------------------------------------------------------------------------
# Missing / malformed token tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_missing_credentials_raises_401():
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(None, db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_invalid_token_raises_401():
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials("not.a.valid.jwt"), db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_expired_token_raises_401():
    user_id = uuid.uuid4()
    token = create_access_token(
        {"sub": str(user_id), "role": "Patient"},
        expires_delta=timedelta(seconds=-1),  # already expired
    )
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials(token), db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_token_missing_sub_raises_401():
    """Token without 'sub' claim should be rejected."""
    token = create_access_token({"role": "Patient"})  # no sub
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials(token), db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_token_invalid_uuid_sub_raises_401():
    """Token with non-UUID sub should be rejected."""
    token = create_access_token({"sub": "not-a-uuid", "role": "Patient"})
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials(token), db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_user_not_found_in_db_raises_401():
    """Valid token but user deleted from DB should return 401."""
    user_id = uuid.uuid4()
    token = create_access_token({"sub": str(user_id), "role": "Patient"})
    db = _make_db(user=None)  # user not found
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials(token), db)
    assert exc_info.value.status_code == 401


@pytest.mark.asyncio
async def test_wrong_secret_raises_401():
    """Token signed with a different secret should be rejected."""
    import jose.jwt as jose_jwt
    from datetime import datetime
    user_id = uuid.uuid4()
    bad_token = jose_jwt.encode(
        {"sub": str(user_id), "role": "Patient", "exp": datetime.utcnow() + timedelta(hours=1)},
        "wrong-secret",
        algorithm="HS256",
    )
    db = _make_db()
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(_make_credentials(bad_token), db)
    assert exc_info.value.status_code == 401
