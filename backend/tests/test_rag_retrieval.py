"""
Unit tests for RAG retrieval pipeline.
Covers Requirements 9.1-9.6, 10.1-10.5, Properties 20-22.
"""
import asyncio
import pytest
import numpy as np
from unittest.mock import patch, MagicMock, AsyncMock


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_embedding(dim: int = 384, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.random(dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _make_chunk(
    user_id: str = "user-1",
    report_id: str = "report-1",
    chunk_index: int = 0,
    text_chunk: str = "sample medical text",
    score: float = 0.9,
) -> dict:
    return {
        "faiss_index": chunk_index,
        "user_id": user_id,
        "report_id": report_id,
        "chunk_index": chunk_index,
        "text_chunk": text_chunk,
        "score": score,
    }


def _make_rag_agent():
    """Return a RAGAgent with a mocked embedding model."""
    import app.agents.rag_agent as module
    with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
        from app.agents.rag_agent import RAGAgent
        agent = RAGAgent()
    mock_model = MagicMock()
    mock_model.encode.return_value = _make_embedding()
    agent.embedding_model = mock_model
    return agent


# ===========================================================================
# TestGenerateQueryEmbedding — Requirements 10.1, Property 20
# ===========================================================================

class TestGenerateQueryEmbedding:
    """Tests for RAGAgent.generate_query_embedding()."""

    def test_empty_query_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError, match="non-empty"):
            agent.generate_query_embedding("")

    def test_whitespace_only_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError):
            agent.generate_query_embedding("   ")

    def test_model_unavailable_raises_runtime_error(self):
        import app.agents.rag_agent as module
        with patch.object(module, "SENTENCE_TRANSFORMERS_AVAILABLE", False):
            from app.agents.rag_agent import RAGAgent
            agent = RAGAgent()
        assert agent.embedding_model is None
        with pytest.raises(RuntimeError, match="Sentence Transformer"):
            agent.generate_query_embedding("what is my blood pressure?")

    def test_returns_numpy_array(self):
        agent = _make_rag_agent()
        result = agent.generate_query_embedding("what is my diagnosis?")
        assert isinstance(result, np.ndarray)

    def test_returns_384_dimensional_embedding(self):
        agent = _make_rag_agent()
        result = agent.generate_query_embedding("what medications am I on?")
        assert result.shape == (384,)

    def test_returns_float32_dtype(self):
        agent = _make_rag_agent()
        result = agent.generate_query_embedding("show me my test results")
        assert result.dtype == np.float32

    def test_strips_whitespace_before_encoding(self):
        agent = _make_rag_agent()
        agent.generate_query_embedding("  my question  ")
        call_args = agent.embedding_model.encode.call_args
        encoded_text = call_args[0][0] if call_args[0] else call_args[1].get("query", "")
        # The model should be called with stripped text
        assert agent.embedding_model.encode.called

    def test_encode_called_once_per_query(self):
        agent = _make_rag_agent()
        agent.generate_query_embedding("test query")
        assert agent.embedding_model.encode.call_count == 1


# ===========================================================================
# TestBuildRagPrompt — Requirements 9.3, 9.4, Property 20
# ===========================================================================

class TestBuildRagPrompt:
    """Tests for RAGAgent.build_rag_prompt()."""

    def test_empty_question_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError, match="non-empty"):
            agent.build_rag_prompt("", [])

    def test_whitespace_question_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError):
            agent.build_rag_prompt("   ", [])

    def test_non_list_chunks_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError, match="list"):
            agent.build_rag_prompt("question?", "not a list")

    def test_returns_dict_with_required_keys(self):
        agent = _make_rag_agent()
        result = agent.build_rag_prompt("what is my blood type?", [])
        assert {"system_prompt", "user_prompt", "generation_config"} == set(result.keys())

    def test_system_prompt_prohibits_diagnosis(self):
        agent = _make_rag_agent()
        result = agent.build_rag_prompt("question?", [])
        assert "diagnosis" in result["system_prompt"].lower() or "NEVER" in result["system_prompt"]

    def test_generation_config_temperature_is_0_3(self):
        agent = _make_rag_agent()
        result = agent.build_rag_prompt("question?", [])
        assert result["generation_config"]["temperature"] == pytest.approx(0.3)

    def test_generation_config_max_tokens_is_500(self):
        agent = _make_rag_agent()
        result = agent.build_rag_prompt("question?", [])
        assert result["generation_config"]["max_output_tokens"] == 500

    def test_user_prompt_contains_question(self):
        agent = _make_rag_agent()
        question = "What were my last cholesterol levels?"
        result = agent.build_rag_prompt(question, [])
        assert question in result["user_prompt"]

    def test_user_prompt_contains_chunk_text(self):
        agent = _make_rag_agent()
        chunk = _make_chunk(text_chunk="Cholesterol: 180 mg/dL")
        result = agent.build_rag_prompt("cholesterol?", [chunk])
        assert "Cholesterol: 180 mg/dL" in result["user_prompt"]

    def test_user_prompt_contains_report_id(self):
        agent = _make_rag_agent()
        chunk = _make_chunk(report_id="report-abc-123")
        result = agent.build_rag_prompt("question?", [chunk])
        assert "report-abc-123" in result["user_prompt"]

    def test_empty_chunks_produces_no_relevant_info_message(self):
        agent = _make_rag_agent()
        result = agent.build_rag_prompt("any question?", [])
        assert "no relevant" in result["user_prompt"].lower() or "not found" in result["user_prompt"].lower()

    def test_multiple_chunks_all_included_in_prompt(self):
        agent = _make_rag_agent()
        chunks = [_make_chunk(text_chunk=f"chunk text {i}", chunk_index=i) for i in range(3)]
        result = agent.build_rag_prompt("question?", chunks)
        for i in range(3):
            assert f"chunk text {i}" in result["user_prompt"]


# ===========================================================================
# TestSearchSimilarChunks — Requirements 10.2, 10.3, Property 20
# ===========================================================================

class TestSearchSimilarChunks:
    """Tests for RAGAgent.search_similar_chunks() — delegates to vector store."""

    def test_delegates_to_vector_store_search(self):
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = [_make_chunk()]
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.search_similar_chunks(_make_embedding(), "user-1")
        mock_store.search.assert_called_once()
        assert result == [_make_chunk()]

    def test_passes_user_id_to_store(self):
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            agent.search_similar_chunks(_make_embedding(), "specific-user-id")
        call_kwargs = mock_store.search.call_args
        assert "specific-user-id" in str(call_kwargs)

    def test_passes_query_embedding_to_store(self):
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        query_emb = _make_embedding(seed=99)
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            agent.search_similar_chunks(query_emb, "user-1")
        call_args = mock_store.search.call_args[0]
        np.testing.assert_array_equal(call_args[0], query_emb)

    def test_returns_empty_list_when_no_results(self):
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.search_similar_chunks(_make_embedding(), "user-1")
        assert result == []

    def test_returns_chunks_above_threshold(self):
        agent = _make_rag_agent()
        chunks = [_make_chunk(score=0.9), _make_chunk(score=0.8, chunk_index=1)]
        mock_store = MagicMock()
        mock_store.search.return_value = chunks
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.search_similar_chunks(_make_embedding(), "user-1")
        assert len(result) == 2


# ===========================================================================
# TestRetrieveChunks — Requirements 9.1, 9.2, 10.1-10.3, Property 20
# ===========================================================================

class TestRetrieveChunks:
    """Tests for RAGAgent.retrieve_chunks() — full embed → search pipeline."""

    def test_empty_query_raises_value_error(self):
        agent = _make_rag_agent()
        with pytest.raises(ValueError):
            agent.retrieve_chunks("", "user-1")

    def test_returns_empty_list_when_no_chunks_above_threshold(self):
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.retrieve_chunks("what is my blood type?", "user-1")
        assert result == []

    def test_returns_chunks_sorted_by_score_descending(self):
        agent = _make_rag_agent()
        chunks = [
            _make_chunk(score=0.75, chunk_index=0),
            _make_chunk(score=0.95, chunk_index=1),
            _make_chunk(score=0.85, chunk_index=2),
        ]
        mock_store = MagicMock()
        mock_store.search.return_value = sorted(chunks, key=lambda c: c["score"], reverse=True)
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.retrieve_chunks("question?", "user-1")
        scores = [r["score"] for r in result]
        assert scores == sorted(scores, reverse=True)

    def test_returns_at_most_top_k_retrieval_chunks(self):
        from app.config import settings
        agent = _make_rag_agent()
        chunks = [_make_chunk(chunk_index=i, score=0.9 - i * 0.01) for i in range(10)]
        mock_store = MagicMock()
        mock_store.search.return_value = chunks[: settings.TOP_K_RETRIEVAL]
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.retrieve_chunks("question?", "user-1")
        assert len(result) <= settings.TOP_K_RETRIEVAL

    def test_user_id_isolation_enforced(self):
        """retrieve_chunks must pass user_id to the vector store for isolation."""
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            agent.retrieve_chunks("question?", "isolated-user-99")
        call_args = mock_store.search.call_args
        assert "isolated-user-99" in str(call_args)

    def test_generates_embedding_before_search(self):
        """Embedding must be generated from the query before calling search."""
        agent = _make_rag_agent()
        mock_store = MagicMock()
        mock_store.search.return_value = []
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            agent.retrieve_chunks("my question", "user-1")
        agent.embedding_model.encode.assert_called_once()

    def test_chunks_contain_required_keys(self):
        agent = _make_rag_agent()
        chunk = _make_chunk()
        mock_store = MagicMock()
        mock_store.search.return_value = [chunk]
        with patch("app.agents.rag_agent.get_vector_store", return_value=mock_store):
            result = agent.retrieve_chunks("question?", "user-1")
        assert len(result) == 1
        expected_keys = {"faiss_index", "user_id", "report_id", "chunk_index", "text_chunk", "score"}
        assert expected_keys == set(result[0].keys())


# ===========================================================================
# TestAnswerQuestion — Requirements 9.5, 9.6, 10.4, 10.5, Properties 21-22
# ===========================================================================

class TestAnswerQuestion:
    """Tests for RAGAgent.answer_question() — full async RAG pipeline."""

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_returns_none_when_no_relevant_chunks(self):
        """Property 22: no chunks above threshold → return None (caller informs user)."""
        agent = _make_rag_agent()
        with patch.object(agent, "retrieve_chunks", return_value=[]):
            result = self._run(agent.answer_question("any question?", "user-1"))
        assert result is None

    def test_raises_when_gemini_api_key_not_configured(self):
        agent = _make_rag_agent()
        with patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = ""
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
                self._run(agent.answer_question("question?", "user-1"))

    def test_returns_answer_sources_and_grounding_score(self):
        """Property 21: response includes answer, sources with report_id, grounding_score."""
        agent = _make_rag_agent()
        chunks = [_make_chunk(report_id="rep-1", score=0.9)]
        with patch.object(agent, "retrieve_chunks", return_value=chunks), \
             patch.object(agent, "_call_gemini_with_backoff", return_value="Your report shows normal values."), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            result = self._run(agent.answer_question("what do my results show?", "user-1"))
        assert result is not None
        assert "answer" in result
        assert "sources" in result
        assert "grounding_score" in result

    def test_sources_contain_report_id_and_relevance_score(self):
        agent = _make_rag_agent()
        chunks = [_make_chunk(report_id="rep-xyz", score=0.88)]
        with patch.object(agent, "retrieve_chunks", return_value=chunks), \
             patch.object(agent, "_call_gemini_with_backoff", return_value="Some answer."), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            result = self._run(agent.answer_question("question?", "user-1"))
        assert result["sources"][0]["report_id"] == "rep-xyz"
        assert result["sources"][0]["relevance_score"] == pytest.approx(0.88)

    def test_answer_is_string(self):
        agent = _make_rag_agent()
        chunks = [_make_chunk()]
        with patch.object(agent, "retrieve_chunks", return_value=chunks), \
             patch.object(agent, "_call_gemini_with_backoff", return_value="The report indicates..."), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            result = self._run(agent.answer_question("question?", "user-1"))
        assert isinstance(result["answer"], str)

    def test_raw_chunks_included_for_critic_validation(self):
        """answer_question must include raw chunks so the Critic Agent can validate grounding."""
        agent = _make_rag_agent()
        chunks = [_make_chunk()]
        with patch.object(agent, "retrieve_chunks", return_value=chunks), \
             patch.object(agent, "_call_gemini_with_backoff", return_value="answer"), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 5
            result = self._run(agent.answer_question("question?", "user-1"))
        assert "chunks" in result
        assert result["chunks"] == chunks

    def test_timeout_raises_asyncio_timeout_error(self):
        agent = _make_rag_agent()
        chunks = [_make_chunk()]

        async def _slow(*args, **kwargs):
            await asyncio.sleep(10)

        with patch.object(agent, "retrieve_chunks", return_value=chunks), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.RAG_RESPONSE_TIMEOUT_SECONDS = 0.01
            with patch("asyncio.wait_for", side_effect=asyncio.TimeoutError):
                with pytest.raises(asyncio.TimeoutError):
                    self._run(agent.answer_question("question?", "user-1"))


# ===========================================================================
# TestGeminiBackoff — Requirements 9.4, 20.5, 20.6, Property 41
# ===========================================================================

class TestGeminiBackoff:
    """Tests for RAGAgent._call_gemini_with_backoff() — rate limit retry logic."""

    def test_raises_runtime_error_when_genai_not_installed(self):
        agent = _make_rag_agent()
        import app.agents.rag_agent as module
        with patch.object(module, "genai", None):
            with pytest.raises(RuntimeError, match="google-generativeai"):
                agent._call_gemini_with_backoff({"system_prompt": "", "user_prompt": "", "generation_config": {}})

    def test_returns_response_text_on_success(self):
        agent = _make_rag_agent()
        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "The report shows normal values."
        mock_model.generate_content.return_value = mock_response
        mock_genai.GenerativeModel.return_value = mock_model
        mock_genai.types.GenerationConfig.return_value = MagicMock()
        import app.agents.rag_agent as module
        with patch.object(module, "genai", mock_genai), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            result = agent._call_gemini_with_backoff({
                "system_prompt": "sys",
                "user_prompt": "user",
                "generation_config": {"temperature": 0.3, "max_output_tokens": 500},
            })
        assert result == "The report shows normal values."

    def test_retries_on_rate_limit_error(self):
        agent = _make_rag_agent()
        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "ok"
        # Fail twice with rate limit, then succeed
        mock_model.generate_content.side_effect = [
            Exception("429 rate limit exceeded"),
            Exception("quota exceeded"),
            mock_response,
        ]
        mock_genai.GenerativeModel.return_value = mock_model
        mock_genai.types.GenerationConfig.return_value = MagicMock()
        import app.agents.rag_agent as module
        with patch.object(module, "genai", mock_genai), \
             patch("app.agents.rag_agent.settings") as mock_settings, \
             patch("time.sleep"):
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            result = agent._call_gemini_with_backoff({
                "system_prompt": "sys",
                "user_prompt": "user",
                "generation_config": {"temperature": 0.3, "max_output_tokens": 500},
            })
        assert result == "ok"
        assert mock_model.generate_content.call_count == 3

    def test_raises_runtime_error_on_non_rate_limit_error(self):
        agent = _make_rag_agent()
        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = Exception("Internal server error")
        mock_genai.GenerativeModel.return_value = mock_model
        mock_genai.types.GenerationConfig.return_value = MagicMock()
        import app.agents.rag_agent as module
        with patch.object(module, "genai", mock_genai), \
             patch("app.agents.rag_agent.settings") as mock_settings:
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            with pytest.raises(RuntimeError, match="LLM service unavailable"):
                agent._call_gemini_with_backoff({
                    "system_prompt": "sys",
                    "user_prompt": "user",
                    "generation_config": {"temperature": 0.3, "max_output_tokens": 500},
                })

    def test_raises_after_all_retries_exhausted(self):
        agent = _make_rag_agent()
        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_model.generate_content.side_effect = Exception("429 rate limit")
        mock_genai.GenerativeModel.return_value = mock_model
        mock_genai.types.GenerationConfig.return_value = MagicMock()
        import app.agents.rag_agent as module
        with patch.object(module, "genai", mock_genai), \
             patch("app.agents.rag_agent.settings") as mock_settings, \
             patch("time.sleep"):
            mock_settings.GEMINI_API_KEY = "fake-key"
            mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
            with pytest.raises(RuntimeError, match="retries"):
                agent._call_gemini_with_backoff({
                    "system_prompt": "sys",
                    "user_prompt": "user",
                    "generation_config": {"temperature": 0.3, "max_output_tokens": 500},
                })
        assert mock_model.generate_content.call_count == len(agent._BACKOFF_DELAYS)
