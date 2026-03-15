"""
Unit tests for the RBAC require_roles dependency (Requirement 3.5, Property 9)
and user data isolation enforcement (Requirement 17, Property 7).
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.security import require_roles, verify_resource_ownership, log_audit_event


def _make_user(role: str = "Patient") -> MagicMock:
    user = MagicMock()
    user.id = uuid.uuid4()
    user.role = role
    return user


# ---------------------------------------------------------------------------
# Helpers to invoke the inner dependency directly
# ---------------------------------------------------------------------------

async def _call_rbac(allowed_roles: list[str], user: MagicMock):
    """Invoke the inner _rbac_dependency with a pre-resolved current_user."""
    dep = require_roles(allowed_roles)
    # The inner async function accepts current_user as a keyword arg
    return await dep.__wrapped__(current_user=user) if hasattr(dep, "__wrapped__") else await dep(current_user=user)


# ---------------------------------------------------------------------------
# Allowed role tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_patient_allowed_when_patient_role_required():
    user = _make_user("Patient")
    dep_fn = require_roles(["Patient"])
    result = await dep_fn(current_user=user)
    assert result is user


@pytest.mark.asyncio
async def test_doctor_allowed_when_doctor_role_required():
    user = _make_user("Doctor")
    dep_fn = require_roles(["Doctor"])
    result = await dep_fn(current_user=user)
    assert result is user


@pytest.mark.asyncio
async def test_user_allowed_when_multiple_roles_permitted():
    patient = _make_user("Patient")
    doctor = _make_user("Doctor")
    dep_fn = require_roles(["Patient", "Doctor"])

    result_patient = await dep_fn(current_user=patient)
    result_doctor = await dep_fn(current_user=doctor)

    assert result_patient is patient
    assert result_doctor is doctor


# ---------------------------------------------------------------------------
# Forbidden role tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_patient_forbidden_when_doctor_role_required():
    user = _make_user("Patient")
    dep_fn = require_roles(["Doctor"])
    with pytest.raises(HTTPException) as exc_info:
        await dep_fn(current_user=user)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_doctor_forbidden_when_patient_role_required():
    user = _make_user("Doctor")
    dep_fn = require_roles(["Patient"])
    with pytest.raises(HTTPException) as exc_info:
        await dep_fn(current_user=user)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_unknown_role_forbidden():
    user = _make_user("Admin")
    dep_fn = require_roles(["Patient", "Doctor"])
    with pytest.raises(HTTPException) as exc_info:
        await dep_fn(current_user=user)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_empty_allowed_roles_always_forbidden():
    """An empty allowed_roles list should deny every user."""
    user = _make_user("Patient")
    dep_fn = require_roles([])
    with pytest.raises(HTTPException) as exc_info:
        await dep_fn(current_user=user)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# Return value tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_user_object_on_success():
    """The dependency should return the user so routes can use it."""
    user = _make_user("Doctor")
    dep_fn = require_roles(["Doctor"])
    result = await dep_fn(current_user=user)
    assert result.id == user.id
    assert result.role == "Doctor"


# ---------------------------------------------------------------------------
# Factory tests
# ---------------------------------------------------------------------------

def test_require_roles_returns_callable():
    dep = require_roles(["Patient"])
    assert callable(dep)


def test_require_roles_different_instances_are_independent():
    """Two calls to require_roles should produce independent dependencies."""
    dep_patient = require_roles(["Patient"])
    dep_doctor = require_roles(["Doctor"])
    assert dep_patient is not dep_doctor


# ===========================================================================
# Data Isolation Tests (Requirement 17, Property 7)
# ===========================================================================

# ---------------------------------------------------------------------------
# verify_resource_ownership tests
# ---------------------------------------------------------------------------

def test_ownership_check_passes_when_same_user():
    """Owner accessing their own resource should not raise."""
    user_id = uuid.uuid4()
    # Should not raise
    verify_resource_ownership(user_id, user_id, "report")


def test_ownership_check_raises_403_for_different_user():
    """Accessing another user's resource must raise HTTP 403."""
    owner_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    with pytest.raises(HTTPException) as exc_info:
        verify_resource_ownership(owner_id, requester_id, "report")
    assert exc_info.value.status_code == 403


def test_ownership_check_raises_403_for_timeline_event():
    """Ownership check works for timeline events too."""
    owner_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    with pytest.raises(HTTPException) as exc_info:
        verify_resource_ownership(owner_id, requester_id, "timeline_event")
    assert exc_info.value.status_code == 403


def test_ownership_check_error_message_does_not_leak_owner_id():
    """Error detail must not expose the real owner's ID (prevents enumeration)."""
    owner_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    with pytest.raises(HTTPException) as exc_info:
        verify_resource_ownership(owner_id, requester_id, "report")
    assert str(owner_id) not in exc_info.value.detail


# ---------------------------------------------------------------------------
# log_audit_event tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_log_audit_event_adds_entry_to_db():
    """log_audit_event should add an AuditLog entry and commit."""
    user_id = uuid.uuid4()
    resource_id = uuid.uuid4()

    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    await log_audit_event(
        db,
        action="test_action",
        user_id=user_id,
        resource_type="report",
        resource_id=resource_id,
        status="success",
    )

    db.add.assert_called_once()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_log_audit_event_for_unauthorized_access():
    """Unauthorized access attempts should be logged with 'denied' status."""
    user_id = uuid.uuid4()
    resource_id = uuid.uuid4()

    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    await log_audit_event(
        db,
        action="unauthorized_report_access",
        user_id=user_id,
        resource_type="report",
        resource_id=resource_id,
        status="denied",
    )

    db.add.assert_called_once()
    added_entry = db.add.call_args[0][0]
    assert added_entry.status == "denied"
    assert added_entry.action == "unauthorized_report_access"
    assert added_entry.user_id == user_id


@pytest.mark.asyncio
async def test_log_audit_event_handles_db_failure_gracefully():
    """If the DB commit fails, log_audit_event should rollback and not raise."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock(side_effect=Exception("DB error"))
    db.rollback = AsyncMock()

    # Should not raise even if DB fails
    await log_audit_event(db, action="test_action", status="success")
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_log_audit_event_without_user_id():
    """Audit events for anonymous access (e.g. emergency profile) should work with no user_id."""
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    await log_audit_event(
        db,
        action="emergency_profile_access",
        user_id=None,
        resource_type="emergency_profile",
        status="success",
    )

    db.add.assert_called_once()
    added_entry = db.add.call_args[0][0]
    assert added_entry.user_id is None


# ---------------------------------------------------------------------------
# Cross-patient isolation: reports endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_report_denies_access_to_other_users_report():
    """
    A user requesting a report owned by another user must receive HTTP 403.
    Validates: Requirement 17.2, Property 7
    """
    from app.api.reports import get_report

    owner_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    report_id = uuid.uuid4()

    # Mock report belonging to owner_id
    mock_report = MagicMock()
    mock_report.id = report_id
    mock_report.user_id = owner_id

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_report

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    requester = MagicMock()
    requester.id = requester_id
    requester.role = "Patient"

    with pytest.raises(HTTPException) as exc_info:
        await get_report(report_id=report_id, current_user=requester, db=db)

    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_get_report_allows_access_to_own_report():
    """
    A user requesting their own report must receive the report data.
    Validates: Requirement 17.1, Property 7
    """
    from app.api.reports import get_report

    user_id = uuid.uuid4()
    report_id = uuid.uuid4()

    mock_report = MagicMock()
    mock_report.id = report_id
    mock_report.user_id = user_id
    mock_report.upload_date = None
    mock_report.report_type = "blood_test"
    mock_report.summary = "Normal results"
    mock_report.processing_status = "completed"
    mock_report.extracted_text = "Some text"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_report

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    current_user = MagicMock()
    current_user.id = user_id
    current_user.role = "Patient"

    response = await get_report(report_id=report_id, current_user=current_user, db=db)
    assert response["report_id"] == str(report_id)


# ---------------------------------------------------------------------------
# Cross-patient isolation: AI endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ask_ai_denies_access_to_other_users_report():
    """
    Passing a report_id belonging to another user in an AI query must raise HTTP 403.
    Validates: Requirement 17.2, Property 7
    """
    from app.api.ai import ask_question, AskQuestionRequest

    owner_id = uuid.uuid4()
    requester_id = uuid.uuid4()
    report_id = uuid.uuid4()

    mock_report = MagicMock()
    mock_report.id = report_id
    mock_report.user_id = owner_id

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_report

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    requester = MagicMock()
    requester.id = requester_id
    requester.role = "Patient"

    body = AskQuestionRequest(question="What are my results?", report_ids=[report_id])

    with pytest.raises(HTTPException) as exc_info:
        await ask_question(body=body, current_user=requester, db=db)

    assert exc_info.value.status_code == 403
