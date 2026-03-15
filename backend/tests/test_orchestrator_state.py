"""
Tests for Orchestrator workflow state management (Task 10.5)

Covers:
- Initial state is PENDING before workflow starts
- State transitions to RUNNING when workflow begins
- State transitions to COMPLETED on success
- State transitions to FAILED when all retries are exhausted
- current_step is updated as each agent runs
- get_workflow_state returns correct state by workflow_id
- workflow_id is included in process_document and process_question results
- Multiple concurrent workflows have independent states
"""
import asyncio
import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.orchestrator import Orchestrator, WorkflowStatus, WorkflowState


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
    chunks = [{"report_id": "r-0", "text_chunk": "Medical text", "score": 0.9, "chunk_index": 0, "faiss_index": 0, "user_id": "u-1"}]
    return {
        "answer": answer,
        "sources": [{"report_id": "r-0", "relevance_score": 0.9}],
        "grounding_score": 1.0,
        "chunks": chunks,
    }


# ---------------------------------------------------------------------------
# WorkflowState dataclass
# ---------------------------------------------------------------------------

def test_workflow_state_defaults():
    state = WorkflowState(workflow_id="wf-1", workflow_type="process_document")
    assert state.status == WorkflowStatus.PENDING
    assert state.current_step is None
    assert state.started_at is None
    assert state.completed_at is None
    assert state.error is None
    assert state.metadata == {}


# ---------------------------------------------------------------------------
# get_workflow_state
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_workflow_state_returns_none_for_unknown_id():
    orchestrator = Orchestrator()
    assert orchestrator.get_workflow_state("nonexistent") is None


@pytest.mark.asyncio
async def test_get_workflow_state_returns_state_by_workflow_id():
    orchestrator = Orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"), \
         patch.object(orchestrator.timeline_agent, "extract_timeline_events", new_callable=AsyncMock, return_value=[]):
        result = await orchestrator.process_document(report_id, user_id)

    wf_id = result["workflow_id"]
    state = orchestrator.get_workflow_state(wf_id)
    assert state is not None
    assert state.workflow_id == wf_id


# ---------------------------------------------------------------------------
# process_document state transitions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_document_state_completed_on_success():
    orchestrator = Orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"), \
         patch.object(orchestrator.timeline_agent, "extract_timeline_events", new_callable=AsyncMock, return_value=[date(2024, 1, 1)]):
        result = await orchestrator.process_document(report_id, user_id)

    state = orchestrator.get_workflow_state(result["workflow_id"])
    assert state.status == WorkflowStatus.COMPLETED
    assert state.started_at is not None
    assert state.completed_at is not None
    assert state.error is None


@pytest.mark.asyncio
async def test_process_document_state_failed_after_max_retries():
    orchestrator = Orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    captured_wf_id = []

    original_start = orchestrator._start_workflow

    def capturing_start(state):
        captured_wf_id.append(state.workflow_id)
        original_start(state)

    orchestrator._start_workflow = capturing_start

    with patch.object(orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, side_effect=RuntimeError("fail")), \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError):
            await orchestrator.process_document(report_id, user_id)

    wf_id = captured_wf_id[0]
    state = orchestrator.get_workflow_state(wf_id)
    assert state.status == WorkflowStatus.FAILED
    assert state.error is not None
    assert "fail" in state.error


@pytest.mark.asyncio
async def test_process_document_current_step_updated():
    orchestrator = Orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    steps_seen = []

    original_ingest = orchestrator.ingestion_agent.process_document

    async def capture_ingest(*args, **kwargs):
        # At this point current_step should be "ingestion"
        wf_states = list(orchestrator._workflow_states.values())
        if wf_states:
            steps_seen.append(wf_states[-1].current_step)
        return "text"

    async def capture_timeline(*args, **kwargs):
        wf_states = list(orchestrator._workflow_states.values())
        if wf_states:
            steps_seen.append(wf_states[-1].current_step)
        return []

    with patch.object(orchestrator.ingestion_agent, "process_document", side_effect=capture_ingest), \
         patch.object(orchestrator.timeline_agent, "extract_timeline_events", side_effect=capture_timeline):
        await orchestrator.process_document(report_id, user_id)

    assert "ingestion" in steps_seen
    assert "timeline" in steps_seen


@pytest.mark.asyncio
async def test_process_document_workflow_id_in_result():
    orchestrator = Orchestrator()
    report_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with patch.object(orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"), \
         patch.object(orchestrator.timeline_agent, "extract_timeline_events", new_callable=AsyncMock, return_value=[]):
        result = await orchestrator.process_document(report_id, user_id)

    assert "workflow_id" in result
    assert result["workflow_id"] is not None
    # Should be a valid UUID
    uuid.UUID(result["workflow_id"])


# ---------------------------------------------------------------------------
# process_question state transitions
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_question_state_completed_on_success():
    orchestrator = Orchestrator()
    question = "What were my CBC results?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()

    with patch.object(orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result), \
         patch.object(orchestrator.critic_agent, "validate_response", new_callable=AsyncMock, return_value=rag_result["answer"]):
        result = await orchestrator.process_question(question, user_id)

    state = orchestrator.get_workflow_state(result["workflow_id"])
    assert state.status == WorkflowStatus.COMPLETED
    assert state.started_at is not None
    assert state.completed_at is not None
    assert state.error is None


@pytest.mark.asyncio
async def test_process_question_state_failed_after_max_retries():
    orchestrator = Orchestrator()
    question = "What is my blood type?"
    user_id = str(uuid.uuid4())

    captured_wf_id = []
    original_start = orchestrator._start_workflow

    def capturing_start(state):
        captured_wf_id.append(state.workflow_id)
        original_start(state)

    orchestrator._start_workflow = capturing_start

    with patch.object(orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, side_effect=RuntimeError("rag fail")), \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError):
            await orchestrator.process_question(question, user_id)

    wf_id = captured_wf_id[0]
    state = orchestrator.get_workflow_state(wf_id)
    assert state.status == WorkflowStatus.FAILED
    assert "rag fail" in state.error


@pytest.mark.asyncio
async def test_process_question_current_step_updated():
    orchestrator = Orchestrator()
    question = "What medications am I on?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()
    steps_seen = []

    async def capture_rag(*args, **kwargs):
        wf_states = list(orchestrator._workflow_states.values())
        if wf_states:
            steps_seen.append(wf_states[-1].current_step)
        return rag_result

    async def capture_critic(*args, **kwargs):
        wf_states = list(orchestrator._workflow_states.values())
        if wf_states:
            steps_seen.append(wf_states[-1].current_step)
        return rag_result["answer"]

    with patch.object(orchestrator.rag_agent, "answer_question", side_effect=capture_rag), \
         patch.object(orchestrator.critic_agent, "validate_response", side_effect=capture_critic):
        await orchestrator.process_question(question, user_id)

    assert "rag" in steps_seen
    assert "critic" in steps_seen


@pytest.mark.asyncio
async def test_process_question_workflow_id_in_result():
    orchestrator = Orchestrator()
    question = "What is my diagnosis?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()

    with patch.object(orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result), \
         patch.object(orchestrator.critic_agent, "validate_response", new_callable=AsyncMock, return_value=rag_result["answer"]):
        result = await orchestrator.process_question(question, user_id)

    assert "workflow_id" in result
    uuid.UUID(result["workflow_id"])


# ---------------------------------------------------------------------------
# Multiple concurrent workflows have independent states
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_concurrent_workflows_have_independent_states():
    orchestrator = Orchestrator()
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()

    async def run_question(q):
        with patch.object(orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result), \
             patch.object(orchestrator.critic_agent, "validate_response", new_callable=AsyncMock, return_value=rag_result["answer"]):
            return await orchestrator.process_question(q, user_id)

    results = await asyncio.gather(
        run_question("Question 1"),
        run_question("Question 2"),
        run_question("Question 3"),
    )

    workflow_ids = [r["workflow_id"] for r in results]
    # All workflow IDs must be unique
    assert len(set(workflow_ids)) == 3

    # Each state is independently COMPLETED
    for wf_id in workflow_ids:
        state = orchestrator.get_workflow_state(wf_id)
        assert state is not None
        assert state.status == WorkflowStatus.COMPLETED


@pytest.mark.asyncio
async def test_concurrent_document_workflows_independent():
    orchestrator = Orchestrator()
    user_id = str(uuid.uuid4())

    async def run_doc(report_id):
        with patch.object(orchestrator.ingestion_agent, "process_document", new_callable=AsyncMock, return_value="text"), \
             patch.object(orchestrator.timeline_agent, "extract_timeline_events", new_callable=AsyncMock, return_value=[]):
            return await orchestrator.process_document(report_id, user_id)

    results = await asyncio.gather(
        run_doc(str(uuid.uuid4())),
        run_doc(str(uuid.uuid4())),
    )

    workflow_ids = [r["workflow_id"] for r in results]
    assert len(set(workflow_ids)) == 2

    for wf_id in workflow_ids:
        state = orchestrator.get_workflow_state(wf_id)
        assert state.status == WorkflowStatus.COMPLETED


# ---------------------------------------------------------------------------
# PENDING state is set before workflow starts (via _create_workflow)
# ---------------------------------------------------------------------------

def test_create_workflow_initial_state_is_pending():
    orchestrator = Orchestrator()
    state = orchestrator._create_workflow("process_document")
    assert state.status == WorkflowStatus.PENDING
    assert orchestrator.get_workflow_state(state.workflow_id) is state


def test_start_workflow_transitions_to_running():
    orchestrator = Orchestrator()
    state = orchestrator._create_workflow("process_document")
    orchestrator._start_workflow(state)
    assert state.status == WorkflowStatus.RUNNING
    assert state.started_at is not None
