"""
Unit tests for emergency token encryption/decryption (Requirements 13, 14)
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.core.security import generate_emergency_token, validate_emergency_token


# ---------------------------------------------------------------------------
# generate_emergency_token
# ---------------------------------------------------------------------------

def test_generate_returns_string_and_datetime():
    user_id = uuid.uuid4()
    token, expires_at = generate_emergency_token(user_id)
    assert isinstance(token, str)
    assert len(token) > 0
    assert isinstance(expires_at, datetime)


def test_generate_expiry_is_one_year():
    user_id = uuid.uuid4()
    before = datetime.now(timezone.utc)
    _, expires_at = generate_emergency_token(user_id)
    after = datetime.now(timezone.utc)

    # expires_at should be ~365 days from now (allow ±2 seconds for test timing)
    expected_min = before + timedelta(days=364, hours=23, seconds=58)
    expected_max = after + timedelta(days=365, seconds=2)
    assert expected_min <= expires_at <= expected_max


def test_generate_tokens_are_unique():
    """Two tokens for the same user must be different (nonce ensures uniqueness)."""
    user_id = uuid.uuid4()
    token1, _ = generate_emergency_token(user_id)
    token2, _ = generate_emergency_token(user_id)
    assert token1 != token2


def test_generate_different_users_different_tokens():
    token1, _ = generate_emergency_token(uuid.uuid4())
    token2, _ = generate_emergency_token(uuid.uuid4())
    assert token1 != token2


# ---------------------------------------------------------------------------
# validate_emergency_token – happy path
# ---------------------------------------------------------------------------

def test_validate_returns_correct_user_id():
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)
    recovered = validate_emergency_token(token)
    assert recovered == user_id


def test_validate_roundtrip_multiple_users():
    for _ in range(5):
        uid = uuid.uuid4()
        token, _ = generate_emergency_token(uid)
        assert validate_emergency_token(token) == uid


# ---------------------------------------------------------------------------
# validate_emergency_token – error cases
# ---------------------------------------------------------------------------

def test_validate_invalid_token_raises_401():
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token("this-is-not-a-valid-token")
    assert exc_info.value.status_code == 401


def test_validate_tampered_token_raises_401():
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)
    # Flip a character in the middle of the token
    mid = len(token) // 2
    tampered = token[:mid] + ("A" if token[mid] != "A" else "B") + token[mid + 1:]
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token(tampered)
    assert exc_info.value.status_code == 401


def test_validate_empty_token_raises_401():
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token("")
    assert exc_info.value.status_code == 401


def test_validate_expired_token_raises_401():
    """Simulate an expired token by patching datetime.now to be in the future."""
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)

    # Advance time by 366 days so the token is expired
    future = datetime.now(timezone.utc) + timedelta(days=366)
    with patch("app.core.security.datetime") as mock_dt:
        mock_dt.now.return_value = future
        mock_dt.fromisoformat = datetime.fromisoformat
        with pytest.raises(HTTPException) as exc_info:
            validate_emergency_token(token)
    assert exc_info.value.status_code == 401
    assert "expired" in exc_info.value.detail.lower()


def test_validate_error_detail_does_not_leak_internals():
    """Error messages should be generic, not expose implementation details."""
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token("garbage")
    detail = exc_info.value.detail.lower()
    # Should not contain stack traces or internal class names
    assert "fernet" not in detail
    assert "traceback" not in detail
