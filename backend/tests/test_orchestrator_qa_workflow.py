"""
Tests for Orchestrator Q&A workflow (Task 10.3): RAG → Critic

Covers:
- Successful end-to-end Q&A workflow (RAG Agent → Critic Agent)
- RAG Agent called before Critic Agent (ordering)
- Critic Agent receives actual source text chunks (not the answer itself)
- Unsafe response replaced with safe disclaimer
- No-relevant-documents case returns informative message
- Retry logic when RAG Agent fails transiently
- Workflow failure after max retries
- Critic Agent failure triggers retry
- process_question result structure
"""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.orchestrator import Orchestrator, _MAX_RETRIES
from app.agents.critic_agent import CriticAgent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_chunks(n: int = 2, text_prefix: str = "Medical text") -> list[dict]:
    return [
        {
            "report_id": f"report-{i}",
            "text_chunk": f"{text_prefix} chunk {i}",
            "score": 0.85,
            "chunk_index": i,
            "faiss_index": i,
            "user_id": "user-1",
        }
        for i in range(n)
    ]


def _make_rag_result(answer: str = "Your CBC results show normal values.", chunks=None) -> dict:
    chunks = chunks or _make_chunks()
    return {
        "answer": answer,
        "sources": [{"report_id": c["report_id"], "relevance_score": c["score"]} for c in chunks],
        "grounding_score": 1.0,
        "chunks": chunks,
    }


# ---------------------------------------------------------------------------
# process_question: success path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_question_returns_answer_on_success():
    """
    Successful Q&A: result contains answer, sources, and grounding_score.
    """
    question = "What were my CBC results?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()
    safe_answer = rag_result["answer"]

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(
        orchestrator.critic_agent, "validate_response", new_callable=AsyncMock, return_value=safe_answer
    ):
        result = await orchestrator.process_question(question, user_id)

    assert result["answer"] == safe_answer
    assert isinstance(result["sources"], list)
    assert "grounding_score" in result


@pytest.mark.asyncio
async def test_process_question_rag_called_before_critic():
    """
    RAG Agent must be invoked before Critic Agent.
    """
    question = "What is my blood pressure?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()
    call_order = []

    async def fake_rag(*args, **kwargs):
        call_order.append("rag")
        return rag_result

    async def fake_critic(*args, **kwargs):
        call_order.append("critic")
        return rag_result["answer"]

    orchestrator = Orchestrator()

    with patch.object(orchestrator.rag_agent, "answer_question", side_effect=fake_rag), \
         patch.object(orchestrator.critic_agent, "validate_response", side_effect=fake_critic):
        await orchestrator.process_question(question, user_id)

    assert call_order == ["rag", "critic"]


@pytest.mark.asyncio
async def test_process_question_critic_receives_source_text_chunks():
    """
    Critic Agent must receive the actual text chunks from RAG, not the answer string.
    This ensures grounding validation is against source documents.
    """
    question = "What medications am I on?"
    user_id = str(uuid.uuid4())
    chunks = _make_chunks(3, text_prefix="Prescription record")
    rag_result = _make_rag_result(chunks=chunks)

    critic_source_chunks_received = []

    async def capture_critic(response, source_chunks, q, uid):
        critic_source_chunks_received.extend(source_chunks)
        return response

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(orchestrator.critic_agent, "validate_response", side_effect=capture_critic):
        await orchestrator.process_question(question, user_id)

    expected_texts = [c["text_chunk"] for c in chunks]
    assert critic_source_chunks_received == expected_texts


@pytest.mark.asyncio
async def test_process_question_critic_does_not_receive_answer_as_chunk():
    """
    Critic Agent must NOT receive the generated answer as a source chunk.
    """
    question = "What is my diagnosis?"
    user_id = str(uuid.uuid4())
    answer = "Your report mentions elevated glucose levels."
    chunks = _make_chunks(2)
    rag_result = _make_rag_result(answer=answer, chunks=chunks)

    critic_source_chunks_received = []

    async def capture_critic(response, source_chunks, q, uid):
        critic_source_chunks_received.extend(source_chunks)
        return response

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(orchestrator.critic_agent, "validate_response", side_effect=capture_critic):
        await orchestrator.process_question(question, user_id)

    # The answer itself must not appear as a source chunk
    assert answer not in critic_source_chunks_received


@pytest.mark.asyncio
async def test_process_question_unsafe_response_replaced_with_disclaimer():
    """
    When Critic Agent detects unsafe content, the safe disclaimer is returned.
    """
    question = "Do I have diabetes?"
    user_id = str(uuid.uuid4())
    unsafe_answer = "You have diabetes based on your glucose levels."
    rag_result = _make_rag_result(answer=unsafe_answer)
    disclaimer = CriticAgent._SAFE_DISCLAIMER

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(
        orchestrator.critic_agent, "validate_response", new_callable=AsyncMock, return_value=disclaimer
    ):
        result = await orchestrator.process_question(question, user_id)

    assert result["answer"] == disclaimer


@pytest.mark.asyncio
async def test_process_question_no_relevant_documents_returns_informative_message():
    """
    When RAG Agent returns None (no relevant chunks), process_question returns
    an informative message without calling the Critic Agent.
    """
    question = "What is my MRI result?"
    user_id = str(uuid.uuid4())

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=None
    ) as mock_rag, patch.object(
        orchestrator.critic_agent, "validate_response", new_callable=AsyncMock
    ) as mock_critic:
        result = await orchestrator.process_question(question, user_id)

    mock_rag.assert_awaited_once()
    mock_critic.assert_not_awaited()
    assert "no relevant" in result["answer"].lower()
    assert result["sources"] == []
    assert result["grounding_score"] == 0.0


@pytest.mark.asyncio
async def test_process_question_sources_passed_through_from_rag():
    """
    Sources from RAG result are included in the final response.
    """
    question = "What were my lab results?"
    user_id = str(uuid.uuid4())
    chunks = _make_chunks(3)
    rag_result = _make_rag_result(chunks=chunks)

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(
        orchestrator.critic_agent, "validate_response", new_callable=AsyncMock,
        return_value=rag_result["answer"]
    ):
        result = await orchestrator.process_question(question, user_id)

    assert len(result["sources"]) == 3
    assert result["sources"][0]["report_id"] == "report-0"


# ---------------------------------------------------------------------------
# process_question: retry logic
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_question_rag_retry_then_success():
    """
    If RAG Agent fails transiently, it should be retried and succeed.
    Critic Agent should then be called normally.
    """
    question = "What is my cholesterol?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()
    attempts = []

    async def flaky_rag(*args, **kwargs):
        attempts.append(1)
        if len(attempts) < 2:
            raise RuntimeError("transient FAISS error")
        return rag_result

    orchestrator = Orchestrator()

    with patch.object(orchestrator.rag_agent, "answer_question", side_effect=flaky_rag), \
         patch.object(
             orchestrator.critic_agent, "validate_response",
             new_callable=AsyncMock, return_value=rag_result["answer"]
         ) as mock_critic, \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_question(question, user_id)

    assert len(attempts) == 2
    mock_critic.assert_awaited_once()
    assert result["answer"] == rag_result["answer"]


@pytest.mark.asyncio
async def test_process_question_rag_fails_all_retries_raises():
    """
    When RAG Agent fails all retries, process_question raises the exception.
    Critic Agent must not be called.
    """
    question = "What is my blood type?"
    user_id = str(uuid.uuid4())

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question",
        new_callable=AsyncMock, side_effect=RuntimeError("embedding model unavailable")
    ) as mock_rag, patch.object(
        orchestrator.critic_agent, "validate_response", new_callable=AsyncMock
    ) as mock_critic, \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError, match="embedding model unavailable"):
            await orchestrator.process_question(question, user_id)

    assert mock_rag.await_count == _MAX_RETRIES
    mock_critic.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_question_critic_retry_then_success():
    """
    If Critic Agent fails transiently, it should be retried and succeed.
    """
    question = "What were my imaging results?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()
    critic_attempts = []

    async def flaky_critic(*args, **kwargs):
        critic_attempts.append(1)
        if len(critic_attempts) < 2:
            raise RuntimeError("transient critic error")
        return rag_result["answer"]

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(orchestrator.critic_agent, "validate_response", side_effect=flaky_critic), \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        result = await orchestrator.process_question(question, user_id)

    assert len(critic_attempts) == 2
    assert result["answer"] == rag_result["answer"]


@pytest.mark.asyncio
async def test_process_question_critic_fails_all_retries_raises():
    """
    When Critic Agent fails all retries, process_question raises the exception.
    """
    question = "What is my hemoglobin level?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()

    orchestrator = Orchestrator()

    with patch.object(
        orchestrator.rag_agent, "answer_question", new_callable=AsyncMock, return_value=rag_result
    ), patch.object(
        orchestrator.critic_agent, "validate_response",
        new_callable=AsyncMock, side_effect=RuntimeError("critic unavailable")
    ) as mock_critic, \
         patch("app.agents.orchestrator.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(RuntimeError, match="critic unavailable"):
            await orchestrator.process_question(question, user_id)

    assert mock_critic.await_count == _MAX_RETRIES


# ---------------------------------------------------------------------------
# process_question: user_id forwarding
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_question_passes_user_id_to_rag_and_critic():
    """
    Both RAG Agent and Critic Agent must receive the correct user_id.
    """
    question = "What is my latest report?"
    user_id = str(uuid.uuid4())
    rag_result = _make_rag_result()

    rag_user_id_received = []
    critic_user_id_received = []

    async def capture_rag(q, uid):
        rag_user_id_received.append(uid)
        return rag_result

    async def capture_critic(response, source_chunks, q, uid):
        critic_user_id_received.append(uid)
        return response

    orchestrator = Orchestrator()

    with patch.object(orchestrator.rag_agent, "answer_question", side_effect=capture_rag), \
         patch.object(orchestrator.critic_agent, "validate_response", side_effect=capture_critic):
        await orchestrator.process_question(question, user_id)

    assert rag_user_id_received == [user_id]
    assert critic_user_id_received == [user_id]
