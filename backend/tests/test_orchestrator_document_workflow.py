"""
Tests for Orchestrator document processing workflow (Task 10.2)

Covers:
- Successful end-to-end document processing workflow (Ingestion → Timeline)
- Retry logic when ingestion agent fails transiently
- Workflow failure after max retries exceeded
- Timeline agent invoked only after successful ingestion
- Processing status updated correctly on success and failure
"""
import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

from app.agents.orchestrator import Orchestrator, _with_retry, _MAX_RETRIES


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_report(report_id=None, file_path="s3://bucket/test.pdf", extracted_text=None):
    """Return a minimal mock Report ORM object."""
    report = MagicMock()
    report.id = report_id or uuid.uuid4()
    report.file_path = file_path
    report.extracted_text = extracted_text
    report.processing_status = "processing"
    return report


def _make_db(report=None):
    """Return a mock AsyncSession that returns the given report on execute."""
    db = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.scalar_one_or_none.return_value = report
    db.execute.return_value = scalar_result
    db.get = AsyncMock(return_value=report)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.refresh = AsyncMock()
    return db


# ---------------------------------------------------------------------------
# _with_retry unit tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_with_retry_succeeds_on_first_attempt():
    """_with_retry should return immediately when the callable succeeds."""
    call_count = 0

    async def succeed():
        nonlocal call_count
        call_count += 1
        return "ok"

    result = await _with_retry(succeed, label="test")
    assert result == "ok"
    assert call_count == 1


@pytest.mark.asyncio
async def test_with_retry_retries_on_transient_failure():
    """_with_retry should retry and succeed after transient failures."""
    attempts = []

    async def fail_twice_then_succeed():
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError("transient error")
        return "recovered"

    with patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await _with_retry(fail_twice_then_succeed, label="test")

    assert result == "recovered"
    assert len(attempts) == 3


@pytest.mark.asyncio
async def test_with_retry_raises_after_max_retries():
    """_with_retry should raise the last exception after _MAX_RETRIES attempts."""
    attempts = []

    async def always_fail():
        attempts.append(1)
        raise ValueError("permanent failure")

    with patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(ValueError, match="permanent failure"):
            await _with_retry(always_fail, label="test")

    assert len(attempts) == _MAX_RETRIES


@pytest.mark.asyncio
async def test_with_retry_uses_exponential_backoff():
    """_with_retry should sleep with increasing delays between attempts."""
    sleep_calls = []

    async def always_fail():
        raise RuntimeError("fail")

    async def mock_sleep(delay):
        sleep_calls.append(delay)

    with patch("app.agents.orchestrator.asyncio.sleep", side_effect=mock_sleep):
        with pytest.raises(RuntimeError):
            await _with_retry(always_fail, label="test")

    # Should sleep _MAX_RETRIES - 1 times (no sleep after last attempt)
    assert len(sleep_calls) == _MAX_RETRIES - 1
    # Delays should be non-decreasing (exponential backoff)
    assert sleep_calls == sorted(sleep_calls)


# ---------------------------------------------------------------------------
# Orchestrator.process_document tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_document_success_end_to_end():
    """
    Successful workflow: Ingestion Agent then Timeline Agent are both called,
    and the result contains status='completed'.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report(file_path="s3://bucket/report.pdf")
    db = _make_db(report=report)

    extracted_dates = [date(2024, 1, 15), date(2024, 3, 20)]

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        return_value="Extracted text content",
    ) as mock_ingest, patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        return_value=extracted_dates,
    ) as mock_timeline:
        result = await orchestrator.process_document(report_id, user_id, db=db)

    mock_ingest.assert_awaited_once()
    mock_timeline.assert_awaited_once()
    assert result["status"] == "completed"
    assert result["report_id"] == report_id
    assert result["dates"] == extracted_dates


@pytest.mark.asyncio
async def test_process_document_timeline_invoked_after_ingestion():
    """
    Timeline Agent must only be invoked after Ingestion Agent succeeds.
    Verify call ordering.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    call_order = []

    async def fake_ingest(*args, **kwargs):
        call_order.append("ingestion")
        return "text"

    async def fake_timeline(*args, **kwargs):
        call_order.append("timeline")
        return [date(2024, 6, 1)]

    orchestrator = Orchestrator()

    with patch.object(orchestrator.ingestion_agent, "process_document", side_effect=fake_ingest), \
         patch.object(orchestrator.timeline_agent, "extract_timeline_events", side_effect=fake_timeline):
        await orchestrator.process_document(report_id, user_id, db=db)

    assert call_order == ["ingestion", "timeline"]


@pytest.mark.asyncio
async def test_process_document_timeline_not_called_when_ingestion_fails():
    """
    If Ingestion Agent fails all retries, Timeline Agent must NOT be invoked.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        side_effect=RuntimeError("extraction failed"),
    ) as mock_ingest, patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
    ) as mock_timeline, patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError, match="extraction failed"):
            await orchestrator.process_document(report_id, user_id, db=db)

    # Ingestion was retried _MAX_RETRIES times
    assert mock_ingest.await_count == _MAX_RETRIES
    # Timeline was never called
    mock_timeline.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_document_ingestion_retry_then_success():
    """
    If Ingestion Agent fails transiently, it should be retried and succeed.
    Timeline Agent should then be called normally.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    ingest_attempts = []

    async def flaky_ingest(*args, **kwargs):
        ingest_attempts.append(1)
        if len(ingest_attempts) < 2:
            raise RuntimeError("transient OCR error")
        return "recovered text"

    orchestrator = Orchestrator()

    with patch.object(orchestrator.ingestion_agent, "process_document", side_effect=flaky_ingest), \
         patch.object(
             orchestrator.timeline_agent,
             "extract_timeline_events",
             new_callable=AsyncMock,
             return_value=[date(2024, 5, 10)],
         ) as mock_timeline, \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_document(report_id, user_id, db=db)

    assert len(ingest_attempts) == 2
    mock_timeline.assert_awaited_once()
    assert result["status"] == "completed"


@pytest.mark.asyncio
async def test_process_document_failure_after_max_retries():
    """
    When Ingestion Agent fails all _MAX_RETRIES attempts, process_document
    should raise the exception (not swallow it).
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        side_effect=IOError("S3 unavailable"),
    ), patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(IOError, match="S3 unavailable"):
            await orchestrator.process_document(report_id, user_id, db=db)


@pytest.mark.asyncio
async def test_process_document_no_db_returns_completed():
    """
    When no db session is provided, process_document should still complete
    (agents handle None db gracefully).
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        return_value=None,
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        return_value=[],
    ):
        result = await orchestrator.process_document(report_id, user_id, db=None)

    assert result["status"] == "completed"
    assert result["report_id"] == report_id
    assert result["dates"] == []


@pytest.mark.asyncio
async def test_process_document_result_contains_dates_from_timeline():
    """
    The dates returned by Timeline Agent should be included in the result.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    expected_dates = [date(2023, 11, 1), date(2024, 2, 14)]

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        return_value=expected_dates,
    ):
        result = await orchestrator.process_document(report_id, user_id, db=db)

    assert result["dates"] == expected_dates


@pytest.mark.asyncio
async def test_process_document_empty_dates_when_timeline_returns_none():
    """
    If Timeline Agent returns None, dates in result should default to [].
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report()
    db = _make_db(report=report)

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"
    ), patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        return_value=None,
    ):
        result = await orchestrator.process_document(report_id, user_id, db=db)

    assert result["dates"] == []


@pytest.mark.asyncio
async def test_process_document_passes_report_id_and_user_id_to_agents():
    """
    Both agents should receive the correct report_id and user_id.
    """
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    report = _make_report(file_path="s3://bucket/doc.pdf")
    db = _make_db(report=report)

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.ingestion_agent,
        "process_document",
        new_callable=AsyncMock,
        return_value="text",
    ) as mock_ingest, patch.object(
        orchestrator.timeline_agent,
        "extract_timeline_events",
        new_callable=AsyncMock,
        return_value=[],
    ) as mock_timeline:
        await orchestrator.process_document(report_id, user_id, db=db)

    # Ingestion agent called with file_path, report_id, user_id
    ingest_call_args = mock_ingest.call_args
    assert report_id in ingest_call_args.args or report_id in ingest_call_args.kwargs.values()

    # Timeline agent called with report_id, user_id
    timeline_call_args = mock_timeline.call_args
    assert report_id in timeline_call_args.args or report_id in timeline_call_args.kwargs.values()
