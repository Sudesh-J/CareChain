"""
Property-based tests for user registration (Properties 1-3).

Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.6

Uses the Hypothesis framework to verify that registration properties hold
across a wide range of generated inputs.
"""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.api.auth import signup
from app.core.security import verify_password
from app.schemas.auth import UserRegisterRequest

from tests.property.conftest import (
    valid_emails,
    valid_names,
    valid_passwords,
    valid_roles,
    invalid_roles,
)


def _db_no_existing_user():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()
    async def _refresh(user):
        user.id = uuid.uuid4()
    db.refresh = AsyncMock(side_effect=_refresh)
    return db


def _db_existing_user():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = MagicMock()
    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    return db


@given(
    name=valid_names,
    email=valid_emails,
    password=valid_passwords,
    role=valid_roles,
)
@settings(max_examples=50)
def test_property_1_registration_creates_account(name, email, password, role):
    """Property 1: For any valid registration data, submitting registration should
    create a new user account with hashed password and return a confirmation message.
    Validates: Requirements 1.1, 1.3, 1.5"""
    body = UserRegisterRequest(name=name, email=email, password=password, role=role)
    db = _db_no_existing_user()
    captured = {}
    def _capture(user):
        captured["user"] = user
    db.add = MagicMock(side_effect=_capture)
    response = asyncio.run(signup(body, db))
    assert response.message == "User registered successfully"
    assert isinstance(response.user_id, uuid.UUID)
    assert "user" in captured
    user = captured["user"]
    assert user.password_hash != password
    assert verify_password(password, user.password_hash)
    assert user.name == name
    assert user.email == email
    assert user.role == role


@given(
    name=valid_names,
    email=valid_emails,
    password=valid_passwords,
    role=valid_roles,
)
@settings(max_examples=50)
def test_property_2_duplicate_email_rejected(name, email, password, role):
    """Property 2: For any email already in the system, attempting to register
    with that email should fail and return an error message.
    Validates: Requirements 1.2, 1.6"""
    body = UserRegisterRequest(name=name, email=email, password=password, role=role)
    db = _db_existing_user()
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(signup(body, db))
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail


@given(
    name=valid_names,
    email=valid_emails,
    password=valid_passwords,
    role=valid_roles,
)
@settings(max_examples=50)
def test_property_3a_valid_roles_accepted(name, email, password, role):
    """Property 3 (valid side): Only Patient and Doctor roles should be accepted.
    Validates: Requirements 1.4"""
    request = UserRegisterRequest(name=name, email=email, password=password, role=role)
    assert request.role in ("Patient", "Doctor")


@given(
    name=valid_names,
    email=valid_emails,
    password=valid_passwords,
    role=invalid_roles,
)
@settings(max_examples=50)
def test_property_3b_invalid_roles_rejected(name, email, password, role):
    """Property 3 (invalid side): Any role other than Patient or Doctor should be rejected.
    Validates: Requirements 1.4"""
    with pytest.raises(ValidationError):
        UserRegisterRequest(name=name, email=email, password=password, role=role)
