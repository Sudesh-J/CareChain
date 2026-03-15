"""
Tests for RAGAgent Gemini 2.5 Flash integration (Task 8.5)

Validates: Requirements 20.1, 20.2, 20.3, 20.4, 20.5, 20.6
Properties 40 and 41 from design doc.
"""
import asyncio
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

import app.agents.rag_agent as rag_module
from app.agents.rag_agent import RAGAgent, EMBEDDING_DIMENSION


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_agent() -> RAGAgent:
    """Create a RAGAgent without loading the embedding model."""
    agent = RAGAgent.__new__(RAGAgent)
    agent.embedding_model = None
    return agent


def _make_chunks(n: int = 2) -> list[dict]:
    return [
        {
            "report_id": f"report-{i}",
            "text_chunk": f"Medical text chunk {i}",
            "score": 0.85,
            "chunk_index": i,
            "faiss_index": i,
            "user_id": "user-1",
        }
        for i in range(n)
    ]


def _make_prompt_dict() -> dict:
    agent = _make_agent()
    return agent.build_rag_prompt("What is my blood pressure?", _make_chunks())


def _mock_genai():
    """Create a mock google.generativeai module."""
    mock_genai = MagicMock()
    mock_genai.types = MagicMock()
    mock_genai.types.GenerationConfig = MagicMock(return_value=MagicMock())
    return mock_genai


# ---------------------------------------------------------------------------
# Unit tests: _call_gemini_with_backoff
# ---------------------------------------------------------------------------

class TestCallGeminiWithBackoff:
    def test_returns_text_on_success(self):
        """On a successful API call, returns the response text."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "Your blood pressure reading was 120/80."

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai):
            result = agent._call_gemini_with_backoff(_make_prompt_dict())

        assert result == "Your blood pressure reading was 120/80."

    def test_uses_gemini_25_flash_model(self):
        """Verifies the model name is gemini-2.5-flash (from settings)."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "response"

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai):
            agent._call_gemini_with_backoff(_make_prompt_dict())

        call_kwargs = mock_genai.GenerativeModel.call_args
        assert "gemini-2.5-flash" in str(call_kwargs)

    def test_uses_system_instruction(self):
        """Verifies system_instruction is passed to GenerativeModel."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "response"
        prompt_dict = _make_prompt_dict()

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai):
            agent._call_gemini_with_backoff(prompt_dict)

        _, kwargs = mock_genai.GenerativeModel.call_args
        assert kwargs.get("system_instruction") == prompt_dict["system_prompt"]

    def test_temperature_03_passed_to_generation_config(self):
        """Verifies temperature=0.3 is passed to GenerationConfig."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "response"

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai):
            agent._call_gemini_with_backoff(_make_prompt_dict())

        _, kwargs = mock_genai.types.GenerationConfig.call_args
        assert kwargs.get("temperature") == 0.3

    def test_max_output_tokens_500_passed_to_generation_config(self):
        """Verifies max_output_tokens=500 is passed to GenerationConfig."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "response"

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai):
            agent._call_gemini_with_backoff(_make_prompt_dict())

        _, kwargs = mock_genai.types.GenerationConfig.call_args
        assert kwargs.get("max_output_tokens") == 500

    def test_rate_limit_error_triggers_retry(self):
        """On a 429/rate-limit error, the method retries."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "success after retry"

        rate_limit_exc = Exception("429 Resource exhausted: rate limit exceeded")
        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise rate_limit_exc
            return mock_response

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = side_effect
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai), patch("time.sleep"):
            result = agent._call_gemini_with_backoff(_make_prompt_dict())

        assert result == "success after retry"
        assert call_count["n"] == 2

    def test_rate_limit_uses_exponential_backoff_delays(self):
        """Rate limit retries use delays of 1, 2, 4, 8 seconds."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "ok"
        sleep_calls = []

        def fail_twice(*args, **kwargs):
            if len(sleep_calls) < 2:
                raise Exception("429 rate limit")
            return mock_response

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = fail_twice
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai), \
             patch("time.sleep", side_effect=lambda d: sleep_calls.append(d)):
            agent._call_gemini_with_backoff(_make_prompt_dict())

        assert sleep_calls == [1, 2]

    def test_all_retries_exhausted_raises_runtime_error(self):
        """When all 4 retries are exhausted on rate limit, raises RuntimeError."""
        agent = _make_agent()

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = Exception("429 quota exceeded")
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai), patch("time.sleep"):
            with pytest.raises(RuntimeError, match="unavailable"):
                agent._call_gemini_with_backoff(_make_prompt_dict())

    def test_non_rate_limit_error_raises_service_unavailable(self):
        """Non-rate-limit API errors raise RuntimeError immediately (no retry)."""
        agent = _make_agent()
        call_count = {"n": 0}

        def fail_with_server_error(*args, **kwargs):
            call_count["n"] += 1
            raise Exception("500 Internal Server Error")

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = fail_with_server_error
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai), patch("time.sleep"):
            with pytest.raises(RuntimeError, match="LLM service unavailable"):
                agent._call_gemini_with_backoff(_make_prompt_dict())

        # Should not retry on non-rate-limit errors
        assert call_count["n"] == 1

    def test_quota_exceeded_keyword_triggers_retry(self):
        """'quota' keyword in error message triggers rate-limit retry."""
        agent = _make_agent()
        mock_response = MagicMock()
        mock_response.text = "ok"
        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise Exception("quota exceeded for this project")
            return mock_response

        mock_genai = _mock_genai()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = side_effect
        mock_genai.GenerativeModel.return_value = mock_model

        with patch.object(rag_module, "genai", mock_genai), patch("time.sleep"):
            result = agent._call_gemini_with_backoff(_make_prompt_dict())

        assert result == "ok"


# ---------------------------------------------------------------------------
# Unit tests: answer_question
# ---------------------------------------------------------------------------

class TestAnswerQuestion:
    def test_raises_if_no_api_key(self):
        """Raises RuntimeError when GEMINI_API_KEY is not configured."""
        agent = _make_agent()
        with patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = ""
            with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
                asyncio.get_event_loop().run_until_complete(
                    agent.answer_question("test?", "user-1")
                )

    def test_returns_none_when_no_chunks(self):
        """Returns None when no relevant chunks are found."""
        agent = _make_agent()
        with patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "test-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            with patch.object(agent, "retrieve_chunks", return_value=[]):
                result = asyncio.get_event_loop().run_until_complete(
                    agent.answer_question("test?", "user-1")
                )
        assert result is None

    def test_returns_answer_with_sources(self):
        """Returns dict with answer, sources, and grounding_score on success."""
        agent = _make_agent()
        chunks = _make_chunks(2)

        with patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "test-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            with patch.object(agent, "retrieve_chunks", return_value=chunks), \
                 patch.object(agent, "_call_gemini_with_backoff", return_value="Your BP was 120/80."):
                result = asyncio.get_event_loop().run_until_complete(
                    agent.answer_question("What is my blood pressure?", "user-1")
                )

        assert result["answer"] == "Your BP was 120/80."
        assert len(result["sources"]) == 2
        assert result["sources"][0]["report_id"] == "report-0"
        assert "relevance_score" in result["sources"][0]
        assert result["grounding_score"] == 1.0

    def test_service_unavailable_propagates(self):
        """RuntimeError from Gemini API propagates out of answer_question."""
        agent = _make_agent()
        chunks = _make_chunks(1)

        with patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "test-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            with patch.object(agent, "retrieve_chunks", return_value=chunks), \
                 patch.object(agent, "_call_gemini_with_backoff",
                              side_effect=RuntimeError("LLM service unavailable")):
                with pytest.raises(RuntimeError, match="LLM service unavailable"):
                    asyncio.get_event_loop().run_until_complete(
                        agent.answer_question("test?", "user-1")
                    )


# ---------------------------------------------------------------------------
# Property-based tests: Property 40 and 41
# ---------------------------------------------------------------------------

@given(
    question=st.text(min_size=1, max_size=100).filter(lambda q: q.strip()),
    n_chunks=st.integers(min_value=1, max_value=5),
)
@hyp_settings(max_examples=30, deadline=5000)
def test_property_40_llm_config_always_correct(question, n_chunks):
    """
    Property 40: For any LLM API call, use Gemini 2.5 Flash, include safety prompts
    prohibiting medical advice, set temperature to 0.3, limit response to 500 tokens.

    **Validates: Requirements 20.1, 20.2, 20.3, 20.4**
    """
    agent = _make_agent()
    chunks = _make_chunks(n_chunks)
    prompt_dict = agent.build_rag_prompt(question, chunks)

    # Verify safety prompt is present
    system = prompt_dict["system_prompt"].lower()
    assert "diagnosis" in system
    assert "treatment" in system or "recommend" in system
    # Verify temperature and token limit
    assert prompt_dict["generation_config"]["temperature"] == 0.3
    assert prompt_dict["generation_config"]["max_output_tokens"] == 500


@given(
    retry_attempt=st.integers(min_value=0, max_value=3),
)
@hyp_settings(max_examples=20, deadline=5000)
def test_property_41_rate_limit_backoff_delays(retry_attempt):
    """
    Property 41 (rate limit part): For any LLM API rate limit error, apply exponential
    backoff with delays [1, 2, 4, 8] seconds.

    **Validates: Requirements 20.5**
    """
    agent = _make_agent()
    # Verify backoff delays are [1, 2, 4, 8]
    assert agent._BACKOFF_DELAYS == [1, 2, 4, 8]
    # Verify delay at retry_attempt index is 2^retry_attempt
    expected_delay = 2 ** retry_attempt
    assert agent._BACKOFF_DELAYS[retry_attempt] == expected_delay


def test_property_41_unavailable_raises_service_error():
    """
    Property 41 (unavailability part): For any API unavailability (non-rate-limit),
    return service unavailable error immediately without retrying.

    **Validates: Requirements 20.6**
    """
    agent = _make_agent()
    call_count = {"n": 0}

    def fail_immediately(*args, **kwargs):
        call_count["n"] += 1
        raise Exception("503 Service Unavailable")

    mock_genai = _mock_genai()
    mock_model = MagicMock()
    mock_model.generate_content.side_effect = fail_immediately
    mock_genai.GenerativeModel.return_value = mock_model

    with patch.object(rag_module, "genai", mock_genai), patch("time.sleep"):
        with pytest.raises(RuntimeError, match="LLM service unavailable"):
            agent._call_gemini_with_backoff(_make_prompt_dict())

    # Must not retry on non-rate-limit errors
    assert call_count["n"] == 1
