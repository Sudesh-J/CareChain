"""
Unit tests for TimelineAgent.store_timeline_events (Task 7.4)

Tests use an in-memory SQLite database via SQLAlchemy async to avoid
requiring a live PostgreSQL instance.
"""
import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from app.agents.timeline_agent import TimelineAgent


# ---------------------------------------------------------------------------
# Helpers / stubs
# ---------------------------------------------------------------------------

def _make_event(
    user_id=None,
    report_id=None,
    event_date=None,
    event_type="blood_test",
    description="CBC ordered.",
    metadata=None,
):
    return {
        "user_id": user_id or str(uuid.uuid4()),
        "report_id": report_id or str(uuid.uuid4()),
        "event_date": event_date or date(2024, 1, 15),
        "event_type": event_type,
        "description": description,
        "metadata": metadata or {},
    }


class _FakeTimelineEvent:
    """Minimal stand-in for the TimelineEvent ORM model."""

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)
        self.id = uuid.uuid4()


# ---------------------------------------------------------------------------
# Async DB session mock factory
# ---------------------------------------------------------------------------

def _make_db(existing_event=None):
    """
    Return a mock AsyncSession.

    If existing_event is not None, the first execute() call returns it
    (simulating a duplicate), otherwise returns None.
    """
    db = AsyncMock()

    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = existing_event
    db.execute.return_value = scalar_result

    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    return db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_store_single_event_calls_add_and_commit():
    """A new event should be added to the session and committed."""
    agent = TimelineAgent()
    db = _make_db(existing_event=None)

    events = [_make_event()]
    stored = await agent.store_timeline_events(events, db)

    db.add.assert_called_once()
    db.commit.assert_awaited_once()
    assert len(stored) == 1


@pytest.mark.asyncio
async def test_store_duplicate_event_is_skipped():
    """When a duplicate exists, no new event should be added."""
    agent = TimelineAgent()
    existing = _FakeTimelineEvent(
        user_id=uuid.uuid4(),
        report_id=uuid.uuid4(),
        event_date=date(2024, 1, 15),
        event_type="blood_test",
        description="CBC",
        event_metadata={},
    )
    db = _make_db(existing_event=existing)

    events = [_make_event()]
    stored = await agent.store_timeline_events(events, db)

    db.add.assert_not_called()
    assert stored == []


@pytest.mark.asyncio
async def test_store_empty_list_does_nothing():
    """Passing an empty list should not touch the database."""
    agent = TimelineAgent()
    db = _make_db()

    stored = await agent.store_timeline_events([], db)

    db.add.assert_not_called()
    db.commit.assert_not_awaited()
    assert stored == []


@pytest.mark.asyncio
async def test_store_multiple_new_events():
    """Multiple new events should all be added and committed once."""
    agent = TimelineAgent()
    db = _make_db(existing_event=None)

    events = [
        _make_event(event_date=date(2024, 1, 15), event_type="blood_test"),
        _make_event(event_date=date(2024, 2, 20), event_type="imaging"),
        _make_event(event_date=date(2024, 3, 10), event_type="visit"),
    ]
    stored = await agent.store_timeline_events(events, db)

    assert db.add.call_count == 3
    db.commit.assert_awaited_once()
    assert len(stored) == 3


@pytest.mark.asyncio
async def test_store_event_with_uuid_user_id():
    """user_id provided as a UUID object (not string) should be accepted."""
    agent = TimelineAgent()
    db = _make_db(existing_event=None)

    event = _make_event()
    event["user_id"] = uuid.uuid4()  # pass as UUID, not str
    stored = await agent.store_timeline_events([event], db)

    assert len(stored) == 1


@pytest.mark.asyncio
async def test_store_event_without_report_id():
    """report_id=None should be handled gracefully."""
    agent = TimelineAgent()
    db = _make_db(existing_event=None)

    event = _make_event()
    event["report_id"] = None
    stored = await agent.store_timeline_events([event], db)

    assert len(stored) == 1


@pytest.mark.asyncio
async def test_store_event_metadata_is_preserved():
    """Metadata dict should be passed through to the ORM object."""
    agent = TimelineAgent()
    db = _make_db(existing_event=None)

    meta = {"test_names": ["CBC"], "medications": ["aspirin"], "hospitals": []}
    event = _make_event(metadata=meta)

    # Capture the TimelineEvent instance passed to db.add
    captured = []
    db.add.side_effect = lambda obj: captured.append(obj)

    await agent.store_timeline_events([event], db)

    assert len(captured) == 1
    assert captured[0].event_metadata == meta


@pytest.mark.asyncio
async def test_store_event_valid_event_types():
    """All valid event types should be stored without error."""
    agent = TimelineAgent()
    valid_types = ["blood_test", "imaging", "surgery", "medication", "visit", "other"]

    for etype in valid_types:
        db = _make_db(existing_event=None)
        event = _make_event(event_type=etype)
        stored = await agent.store_timeline_events([event], db)
        assert len(stored) == 1, f"Expected 1 stored event for type '{etype}'"
