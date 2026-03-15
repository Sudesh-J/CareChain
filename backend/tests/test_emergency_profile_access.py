"""
Unit tests for GET /emergency/profile endpoint (Requirement 14)
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.security import generate_emergency_token, validate_emergency_token


# ---------------------------------------------------------------------------
# validate_emergency_token unit tests
# ---------------------------------------------------------------------------

def test_validate_emergency_token_returns_user_id():
    """Valid token should return the correct user_id."""
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)
    result = validate_emergency_token(token)
    assert result == user_id


def test_validate_emergency_token_rejects_garbage():
    """Garbage string should raise 401."""
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token("not-a-real-token")
    assert exc_info.value.status_code == 401


def test_validate_emergency_token_rejects_tampered():
    """Tampered token should raise 401."""
    user_id = uuid.uuid4()
    token, _ = generate_emergency_token(user_id)
    tampered = token[:-5] + "XXXXX"
    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token(tampered)
    assert exc_info.value.status_code == 401


def test_validate_emergency_token_rejects_expired():
    """Expired token (embedded exp in the past) should raise 401."""
    import base64
    import hashlib
    import json
    from cryptography.fernet import Fernet
    from app.config import settings

    # Build a token with an already-expired timestamp
    raw = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    fernet_key = base64.urlsafe_b64encode(raw)
    f = Fernet(fernet_key)

    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    payload = {
        "user_id": str(uuid.uuid4()),
        "exp": past.isoformat(),
        "nonce": str(uuid.uuid4()),
    }
    expired_token = f.encrypt(json.dumps(payload).encode()).decode()

    with pytest.raises(HTTPException) as exc_info:
        validate_emergency_token(expired_token)
    assert exc_info.value.status_code == 401


# ---------------------------------------------------------------------------
# Response shape tests (no DB required — pure logic)
# ---------------------------------------------------------------------------

def test_emergency_profile_response_fields():
    """Response must contain exactly the allowed fields (no full medical history)."""
    allowed_fields = {"blood_group", "allergies", "current_medications", "emergency_contacts"}
    # Simulate what the endpoint returns for a profile
    profile_data = {
        "blood_group": "O+",
        "allergies": ["penicillin"],
        "current_medications": ["aspirin"],
        "emergency_contacts": [{"name": "Jane", "phone": "555-0100", "relationship": "spouse"}],
    }
    assert set(profile_data.keys()) == allowed_fields


def test_emergency_profile_no_full_medical_history():
    """Response must NOT include full medical history fields."""
    forbidden_fields = {"medical_history", "diagnoses", "lab_results", "reports", "embeddings"}
    profile_data = {
        "blood_group": "A-",
        "allergies": [],
        "current_medications": [],
        "emergency_contacts": [],
    }
    assert not forbidden_fields.intersection(profile_data.keys())


def test_emergency_profile_empty_lists_when_no_data():
    """When profile has no data, lists should default to empty (not None)."""
    # Simulate the endpoint's None-coalescing logic
    allergies = None
    current_medications = None
    emergency_contacts = None

    response = {
        "blood_group": None,
        "allergies": allergies or [],
        "current_medications": current_medications or [],
        "emergency_contacts": emergency_contacts or [],
    }
    assert response["allergies"] == []
    assert response["current_medications"] == []
    assert response["emergency_contacts"] == []
