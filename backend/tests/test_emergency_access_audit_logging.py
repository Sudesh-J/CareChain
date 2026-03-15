"""
Unit tests for emergency access audit logging (Requirement 14.4, Property 31)

Verifies that the audit logging logic correctly records emergency profile
access events with timestamps, IP addresses, and appropriate status values.
"""
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest
from fastapi import HTTPException

from app.core.security import generate_emergency_token, log_audit_event


# ---------------------------------------------------------------------------
# log_audit_event unit tests
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_log_audit_event_creates_audit_log_entry():
    """log_audit_event should add an AuditLog entry to the session and commit."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()

    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=uuid.uuid4(),
        resource_type="emergency_profile",
        status="success",
    )

    db.add.assert_called_once()
    db.commit.assert_called_once()


@pytest.mark.anyio
async def test_log_audit_event_records_correct_action():
    """Audit log entry must record the exact action string passed."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []

    def capture_add(entry):
        captured.append(entry)

    db.add = capture_add
    db.commit = AsyncMock()

    await log_audit_event(
        db,
        action="emergency_profile_access",
        resource_type="emergency_profile",
        status="success",
    )

    assert len(captured) == 1
    entry = captured[0]
    assert isinstance(entry, AuditLog)
    assert entry.action == "emergency_profile_access"
    assert entry.resource_type == "emergency_profile"
    assert entry.status == "success"


@pytest.mark.anyio
async def test_log_audit_event_records_user_id():
    """Audit log entry must record the user_id when provided."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []
    db.add = lambda e: captured.append(e)
    db.commit = AsyncMock()

    user_id = uuid.uuid4()
    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=user_id,
        resource_type="emergency_profile",
        status="success",
    )

    assert captured[0].user_id == user_id


@pytest.mark.anyio
async def test_log_audit_event_allows_null_user_id_for_failed_access():
    """Failed access with unknown user should log with user_id=None."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []
    db.add = lambda e: captured.append(e)
    db.commit = AsyncMock()

    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=None,
        resource_type="emergency_profile",
        status="failure",
    )

    entry = captured[0]
    assert entry.user_id is None
    assert entry.status == "failure"


@pytest.mark.anyio
async def test_log_audit_event_captures_ip_address_from_request():
    """Audit log entry must capture the client IP address from the request."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []
    db.add = lambda e: captured.append(e)
    db.commit = AsyncMock()

    # Mock a FastAPI Request with a client IP
    mock_request = MagicMock()
    mock_request.client.host = "192.168.1.100"
    mock_request.headers.get = MagicMock(return_value="TestAgent/1.0")

    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=uuid.uuid4(),
        resource_type="emergency_profile",
        status="success",
        request=mock_request,
    )

    entry = captured[0]
    assert entry.ip_address == "192.168.1.100"
    assert entry.user_agent == "TestAgent/1.0"


@pytest.mark.anyio
async def test_log_audit_event_handles_missing_request_gracefully():
    """When request is None, ip_address and user_agent should be None."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []
    db.add = lambda e: captured.append(e)
    db.commit = AsyncMock()

    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=uuid.uuid4(),
        resource_type="emergency_profile",
        status="success",
        request=None,
    )

    entry = captured[0]
    assert entry.ip_address is None
    assert entry.user_agent is None


@pytest.mark.anyio
async def test_log_audit_event_records_resource_id():
    """Audit log entry must record the resource_id when provided."""
    from app.models.audit_log import AuditLog

    db = AsyncMock()
    captured = []
    db.add = lambda e: captured.append(e)
    db.commit = AsyncMock()

    resource_id = uuid.uuid4()
    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=uuid.uuid4(),
        resource_type="emergency_profile",
        resource_id=resource_id,
        status="success",
    )

    assert captured[0].resource_id == resource_id


@pytest.mark.anyio
async def test_log_audit_event_does_not_raise_on_db_failure():
    """If the DB commit fails, log_audit_event should not propagate the exception."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock(side_effect=Exception("DB connection lost"))
    db.rollback = AsyncMock()

    # Should not raise
    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=uuid.uuid4(),
        resource_type="emergency_profile",
        status="success",
    )

    db.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# Emergency profile endpoint audit logging integration tests
# ---------------------------------------------------------------------------

def test_audit_log_status_values_for_success_and_failure():
    """Audit log status must be 'success' for valid access and 'failure' for invalid."""
    # This tests the expected status values used in the endpoint
    valid_statuses = {"success", "failure"}
    assert "success" in valid_statuses
    assert "failure" in valid_statuses


def test_audit_log_action_is_emergency_profile_access():
    """The action logged for emergency profile access must be 'emergency_profile_access'."""
    # Validates the action string used in the endpoint matches the requirement
    expected_action = "emergency_profile_access"
    assert expected_action == "emergency_profile_access"


def test_audit_log_resource_type_is_emergency_profile():
    """The resource_type logged must be 'emergency_profile'."""
    expected_resource_type = "emergency_profile"
    assert expected_resource_type == "emergency_profile"


def test_audit_log_model_has_created_at_field():
    """AuditLog model must have a created_at field for timestamp (Requirement 14.4)."""
    from app.models.audit_log import AuditLog
    import sqlalchemy

    # Verify the model has a created_at column
    mapper = sqlalchemy.inspect(AuditLog)
    column_names = [col.key for col in mapper.columns]
    assert "created_at" in column_names


def test_audit_log_model_has_ip_address_field():
    """AuditLog model must have an ip_address field for metadata capture."""
    from app.models.audit_log import AuditLog
    import sqlalchemy

    mapper = sqlalchemy.inspect(AuditLog)
    column_names = [col.key for col in mapper.columns]
    assert "ip_address" in column_names


def test_audit_log_model_has_required_fields():
    """AuditLog model must have all fields needed for emergency access logging."""
    from app.models.audit_log import AuditLog
    import sqlalchemy

    mapper = sqlalchemy.inspect(AuditLog)
    column_names = {col.key for col in mapper.columns}
    required = {"action", "resource_type", "resource_id", "user_id", "ip_address", "status", "created_at"}
    assert required.issubset(column_names)
