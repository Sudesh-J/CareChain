"""
Tests for Orchestrator error handling and graceful degradation (Task 10.6)

Covers:
- Timeline Agent failure: workflow completes with warning, not failure
- Circuit breaker: opens after threshold consecutive Gemini failures
- Circuit breaker: rejects calls immediately when open
- Circuit breaker: resets after cooldown
- FAISS fallback to PostgreSQL full-text search
- Structured error logging (user_id, request_id, error_type in logs)
- User-friendly error messages (no stack traces exposed)
- Database transaction rollback on ingestion failure
"""
import asyncio
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.orchestrator import (
    Orchestrator,
    WorkflowStatus,
    _CircuitBreakerState,
    _CIRCUIT_BREAKER_THRESHOLD,
    _CIRCUIT_BREAKER_COOLDOWN,
    _user_friendly_message,
    _log_error,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db():
    db = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = None
    db.execute.return_value = scalar_result
    db.get = AsyncMock(return_value=None)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.refresh = AsyncMock()
    return db


def _make_rag_result(answer="Your CBC results show normal values."):
    chunks = [
        {
            "report_id": "r-0",
            "text_chunk": "Medical text",
            "score": 0.9,
            "chunk_index": 0,
            "faiss_index": 0,
            "user_id": "u-1",
        }
    ]
    return {
        "answer": answer,
        "sources": [{"report_id": "r-0", "relevance_score": 0.9}],
        "grounding_score": 1.0,
        "chunks": chunks,
    }


def _fresh_orchestrator():
    """Return an Orchestrator with a fresh circuit breaker (avoids cross-test pollution)."""
    orch = Orchestrator()
    # Reset class-level circuit breaker state
    Orchestrator._gemini_circuit = _CircuitBreakerState()
    return orch


# ---------------------------------------------------------------------------
# Graceful degradation: Timeline Agent failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_timeline_failure_does_not_fail_workflow():
    """
    If Timeline Agent fails, process_document should still complete successfully
    (graceful degradation) rather than raising an exception.
    """
    orchestrator = _fresh_orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(
        orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        side_effect=RuntimeError("timeline DB error"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_document(report_id, user_id)

    assert result["status"] == "completed"
    assert result["report_id"] == report_id
    assert result["dates"] == []


@pytest.mark.asyncio
async def test_timeline_failure_adds_warning_to_result():
    """
    When Timeline Agent fails, the result should include a warning about manual review.
    """
    orchestrator = _fresh_orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(
        orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        side_effect=RuntimeError("timeline extraction error"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_document(report_id, user_id)

    assert "warnings" in result
    assert len(result["warnings"]) > 0
    assert any("manual review" in w.lower() for w in result["warnings"])


@pytest.mark.asyncio
async def test_timeline_failure_workflow_state_is_completed():
    """
    Even when Timeline Agent fails, the workflow state should be COMPLETED
    (not FAILED), because timeline failure is gracefully degraded.
    """
    orchestrator = _fresh_orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(
        orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        side_effect=RuntimeError("timeline error"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_document(report_id, user_id)

    state = orchestrator.get_workflow_state(result["workflow_id"])
    assert state.status == WorkflowStatus.COMPLETED


@pytest.mark.asyncio
async def test_ingestion_failure_still_fails_workflow():
    """
    Ingestion Agent failure (after all retries) should still fail the workflow —
    only Timeline Agent failure is gracefully degraded.
    """
    orchestrator = _fresh_orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        side_effect=RuntimeError("ingestion failed"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError, match="ingestion failed"):
            await orchestrator.process_document(report_id, user_id)


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------

def test_circuit_breaker_opens_after_threshold_failures():
    """
    After _CIRCUIT_BREAKER_THRESHOLD consecutive failures, the circuit should open.
    """
    cb = _CircuitBreakerState()
    assert not cb.is_open()

    for _ in range(_CIRCUIT_BREAKER_THRESHOLD):
        cb.record_failure()

    assert cb.is_open()


def test_circuit_breaker_resets_on_success():
    """
    A successful call should reset the circuit breaker.
    """
    cb = _CircuitBreakerState()
    for _ in range(_CIRCUIT_BREAKER_THRESHOLD):
        cb.record_failure()
    assert cb.is_open()

    cb.record_success()
    assert not cb.is_open()
    assert cb.consecutive_failures == 0


def test_circuit_breaker_not_open_below_threshold():
    """
    Circuit should remain closed if failures are below the threshold.
    """
    cb = _CircuitBreakerState()
    for _ in range(_CIRCUIT_BREAKER_THRESHOLD - 1):
        cb.record_failure()
    assert not cb.is_open()


def test_circuit_breaker_resets_after_cooldown():
    """
    After the cooldown period, the circuit should automatically close.
    """
    from datetime import timedelta

    cb = _CircuitBreakerState()
    for _ in range(_CIRCUIT_BREAKER_THRESHOLD):
        cb.record_failure()
    assert cb.is_open()

    # Backdate opened_at to simulate cooldown elapsed
    cb.opened_at = datetime.now(timezone.utc) - timedelta(seconds=_CIRCUIT_BREAKER_COOLDOWN + 1)

    assert not cb.is_open()
    assert cb.consecutive_failures == 0


@pytest.mark.asyncio
async def test_process_question_raises_when_circuit_open():
    """
    When the Gemini circuit breaker is open, process_question should raise
    RuntimeError immediately without calling the RAG agent.
    """
    orchestrator = _fresh_orchestrator()
    # Force circuit open
    for _ in range(_CIRCUIT_BREAKER_THRESHOLD):
        Orchestrator._gemini_circuit.record_failure()

    question = "What is my blood type?"
    user_id = str(uuid.uuid4())

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock
    ) as mock_rag:
        with pytest.raises(RuntimeError, match="circuit breaker open"):
            await orchestrator.process_question(question, user_id)

    mock_rag.assert_not_awaited()

    # Reset for other tests
    Orchestrator._gemini_circuit = _CircuitBreakerState()


@pytest.mark.asyncio
async def test_circuit_breaker_increments_on_gemini_failure():
    """
    A non-FAISS RAG failure should increment the circuit breaker counter.
    """
    orchestrator = _fresh_orchestrator()
    question = "What is my diagnosis?"
    user_id = str(uuid.uuid4())

    initial_failures = Orchestrator._gemini_circuit.consecutive_failures

    with patch.object(
        orchestrator.rag_agent,
        "answer_question",
        new_callable=AsyncMock,
        side_effect=RuntimeError("LLM service unavailable"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError):
            await orchestrator.process_question(question, user_id)

    # Each retry increments the counter; _MAX_RETRIES = 3 attempts
    assert Orchestrator._gemini_circuit.consecutive_failures > initial_failures

    # Reset for other tests
    Orchestrator._gemini_circuit = _CircuitBreakerState()


# ---------------------------------------------------------------------------
# FAISS fallback to PostgreSQL
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fallback_pg_search_returns_empty_without_db():
    """
    _fallback_pg_search should return an empty list when no DB session is provided.
    """
    orchestrator = _fresh_orchestrator()
    result = await orchestrator._fallback_pg_search("test question", "user-1", db=None)
    assert result == []


@pytest.mark.asyncio
async def test_fallback_pg_search_returns_chunks_from_db():
    """
    _fallback_pg_search should return chunk dicts from PostgreSQL rows.
    """
    orchestrator = _fresh_orchestrator()
    user_id = str(uuid.uuid4())

    # Mock DB row
    mock_row = MagicMock()
    mock_row.report_id = str(uuid.uuid4())
    mock_row.text_chunk = "Patient had elevated glucose levels."
    mock_row.score = 0.75

    mock_result = MagicMock()
    mock_result.fetchall.return_value = [mock_row]

    db = AsyncMock()
    db.execute = AsyncMock(return_value=mock_result)

    chunks = await orchestrator._fallback_pg_search("glucose levels", user_id, db=db)

    assert len(chunks) == 1
    assert chunks[0]["report_id"] == mock_row.report_id
    assert chunks[0]["text_chunk"] == mock_row.text_chunk
    assert chunks[0]["score"] == 0.75
    assert chunks[0]["user_id"] == user_id
    assert chunks[0]["faiss_index"] == -1  # sentinel for PG fallback


@pytest.mark.asyncio
async def test_fallback_pg_search_returns_empty_on_db_error():
    """
    If the PostgreSQL fallback query itself fails, return empty list (don't raise).
    """
    orchestrator = _fresh_orchestrator()
    db = AsyncMock()
    db.execute = AsyncMock(side_effect=Exception("DB connection lost"))

    result = await orchestrator._fallback_pg_search("test", "user-1", db=db)
    assert result == []


# ---------------------------------------------------------------------------
# User-friendly error messages
# ---------------------------------------------------------------------------

def test_user_friendly_message_circuit_breaker():
    exc = RuntimeError("circuit breaker open: Gemini API service unavailable")
    msg = _user_friendly_message(exc)
    assert "temporarily unavailable" in msg.lower()
    assert "stack" not in msg.lower()
    assert "traceback" not in msg.lower()


def test_user_friendly_message_timeout():
    exc = asyncio.TimeoutError()
    msg = _user_friendly_message(exc)
    assert "timed out" in msg.lower()


def test_user_friendly_message_rate_limit():
    exc = RuntimeError("rate limit exceeded: quota exhausted")
    msg = _user_friendly_message(exc)
    assert "busy" in msg.lower() or "try again" in msg.lower()


def test_user_friendly_message_generic():
    exc = ValueError("some internal error with details")
    msg = _user_friendly_message(exc)
    # Should be generic, not expose internal details
    assert "unexpected error" in msg.lower()
    assert "some internal error" not in msg


# ---------------------------------------------------------------------------
# Structured error logging
# ---------------------------------------------------------------------------

def test_log_error_includes_required_fields(caplog):
    """
    _log_error should log timestamp, user_id, request_id, and error_type.
    """
    import logging
    with caplog.at_level(logging.ERROR, logger="app.agents.orchestrator"):
        _log_error(
            "test_event",
            RuntimeError("test error"),
            user_id="user-123",
            request_id="req-456",
        )

    assert len(caplog.records) >= 1
    log_msg = caplog.records[-1].message
    assert "test_event" in log_msg
    assert "user-123" in log_msg
    assert "req-456" in log_msg


def test_log_error_does_not_expose_stack_trace_to_user():
    """
    _log_error should log internally but the user-facing message should never
    contain stack trace details. This is enforced by _user_friendly_message.
    """
    exc = RuntimeError("internal DB error at line 42 in module xyz")
    user_msg = _user_friendly_message(exc)
    # User message must not contain internal details
    assert "line 42" not in user_msg
    assert "module xyz" not in user_msg
    assert "internal DB error" not in user_msg


# ---------------------------------------------------------------------------
# Database transaction rollback on ingestion failure
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_db_rollback_called_on_ingestion_failure():
    """
    When Ingestion Agent fails (after all retries), the DB session should be
    rolled back to maintain consistency.
    """
    orchestrator = _fresh_orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    db = _make_db()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        side_effect=RuntimeError("extraction failed"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError):
            await orchestrator.process_document(report_id, user_id, db=db)

    db.rollback.assert_awaited()
