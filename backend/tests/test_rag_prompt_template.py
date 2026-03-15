"""
Tests for RAGAgent.build_rag_prompt (Task 8.4)

Validates: Requirements 9.3, 9.5, 20.2, 20.3, 20.4
"""
import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from app.agents.rag_agent import RAGAgent


@pytest.fixture(scope="module")
def agent():
    """RAGAgent instance (no model needed for prompt building)."""
    a = RAGAgent.__new__(RAGAgent)
    a.embedding_model = None
    return a


def _make_chunk(report_id: str = "report-1", text: str = "Blood pressure 120/80.", score: float = 0.85) -> dict:
    return {"report_id": report_id, "text_chunk": text, "score": score, "chunk_index": 0}


# ---------------------------------------------------------------------------
# Return structure
# ---------------------------------------------------------------------------

class TestBuildRagPromptStructure:
    def test_returns_dict(self, agent):
        result = agent.build_rag_prompt("What is my blood pressure?", [_make_chunk()])
        assert isinstance(result, dict)

    def test_has_required_keys(self, agent):
        result = agent.build_rag_prompt("What is my blood pressure?", [_make_chunk()])
        assert "system_prompt" in result
        assert "user_prompt" in result
        assert "generation_config" in result

    def test_generation_config_temperature(self, agent):
        result = agent.build_rag_prompt("What is my blood pressure?", [_make_chunk()])
        assert result["generation_config"]["temperature"] == 0.3

    def test_generation_config_max_output_tokens(self, agent):
        result = agent.build_rag_prompt("What is my blood pressure?", [_make_chunk()])
        assert result["generation_config"]["max_output_tokens"] == 500


# ---------------------------------------------------------------------------
# System prompt safety requirements
# ---------------------------------------------------------------------------

class TestSystemPromptSafety:
    UNSAFE_PHRASES = ["you should", "I recommend", "you have", "diagnosis"]

    def test_system_prompt_is_non_empty(self, agent):
        result = agent.build_rag_prompt("What is my blood pressure?", [_make_chunk()])
        assert result["system_prompt"].strip()

    def test_system_prompt_prohibits_diagnosis(self, agent):
        system = agent.build_rag_prompt("test?", [_make_chunk()])["system_prompt"].lower()
        assert "diagnosis" in system

    def test_system_prompt_prohibits_treatment(self, agent):
        system = agent.build_rag_prompt("test?", [_make_chunk()])["system_prompt"].lower()
        assert "treatment" in system or "recommend" in system

    def test_system_prompt_prohibits_medication_dosage(self, agent):
        system = agent.build_rag_prompt("test?", [_make_chunk()])["system_prompt"].lower()
        assert "medication" in system or "dosage" in system or "prescri" in system

    @pytest.mark.parametrize("phrase", UNSAFE_PHRASES)
    def test_system_prompt_mentions_prohibited_phrases(self, agent, phrase):
        """System prompt must explicitly list the prohibited phrases."""
        system = agent.build_rag_prompt("test?", [_make_chunk()])["system_prompt"].lower()
        assert phrase.lower() in system


# ---------------------------------------------------------------------------
# User prompt content
# ---------------------------------------------------------------------------

class TestUserPromptContent:
    def test_user_prompt_contains_question(self, agent):
        question = "What were my cholesterol levels?"
        result = agent.build_rag_prompt(question, [_make_chunk()])
        assert question in result["user_prompt"]

    def test_user_prompt_contains_chunk_text(self, agent):
        chunk = _make_chunk(text="Hemoglobin A1c: 5.7%")
        result = agent.build_rag_prompt("What is my A1c?", [chunk])
        assert "Hemoglobin A1c: 5.7%" in result["user_prompt"]

    def test_user_prompt_contains_report_id(self, agent):
        chunk = _make_chunk(report_id="report-abc-123")
        result = agent.build_rag_prompt("test?", [chunk])
        assert "report-abc-123" in result["user_prompt"]

    def test_user_prompt_contains_score(self, agent):
        chunk = _make_chunk(score=0.92)
        result = agent.build_rag_prompt("test?", [chunk])
        assert "0.92" in result["user_prompt"]

    def test_user_prompt_includes_all_chunks(self, agent):
        chunks = [
            _make_chunk(report_id="r1", text="Chunk one text"),
            _make_chunk(report_id="r2", text="Chunk two text"),
            _make_chunk(report_id="r3", text="Chunk three text"),
        ]
        result = agent.build_rag_prompt("test?", chunks)
        for chunk in chunks:
            assert chunk["text_chunk"] in result["user_prompt"]

    def test_user_prompt_numbers_excerpts(self, agent):
        chunks = [_make_chunk(text=f"text {i}") for i in range(3)]
        result = agent.build_rag_prompt("test?", chunks)
        assert "Excerpt 1" in result["user_prompt"]
        assert "Excerpt 2" in result["user_prompt"]
        assert "Excerpt 3" in result["user_prompt"]

    def test_empty_chunks_produces_no_relevant_message(self, agent):
        result = agent.build_rag_prompt("What is my blood type?", [])
        assert "no relevant" in result["user_prompt"].lower() or "not found" in result["user_prompt"].lower()

    def test_question_whitespace_stripped(self, agent):
        result = agent.build_rag_prompt("  What is my blood type?  ", [_make_chunk()])
        assert "What is my blood type?" in result["user_prompt"]
        assert "  What is my blood type?  " not in result["user_prompt"]


# ---------------------------------------------------------------------------
# Validation / error handling
# ---------------------------------------------------------------------------

class TestBuildRagPromptValidation:
    def test_empty_question_raises_value_error(self, agent):
        with pytest.raises(ValueError):
            agent.build_rag_prompt("", [_make_chunk()])

    def test_whitespace_only_question_raises_value_error(self, agent):
        with pytest.raises(ValueError):
            agent.build_rag_prompt("   ", [_make_chunk()])

    def test_non_list_chunks_raises_value_error(self, agent):
        with pytest.raises(ValueError):
            agent.build_rag_prompt("test?", "not a list")


# ---------------------------------------------------------------------------
# Property-based tests
# ---------------------------------------------------------------------------

chunk_strategy = st.fixed_dictionaries({
    "report_id": st.text(min_size=1, max_size=30),
    "text_chunk": st.text(min_size=1, max_size=200),
    "score": st.floats(min_value=0.7, max_value=1.0, allow_nan=False),
    "chunk_index": st.integers(min_value=0, max_value=100),
})

question_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs"), whitelist_characters="?.,'-"),
    min_size=1,
    max_size=200,
).filter(lambda q: q.strip())


@given(
    question=question_strategy,
    chunks=st.lists(chunk_strategy, min_size=0, max_size=5),
)
@hyp_settings(max_examples=50, deadline=5000)
def test_property_prompt_always_contains_question(question, chunks):
    """
    Property 40 / Req 9.3, 9.5: For any non-empty question and any list of chunks,
    the user_prompt must always contain the question text.

    **Validates: Requirements 9.3, 9.5**
    """
    a = RAGAgent.__new__(RAGAgent)
    a.embedding_model = None
    result = a.build_rag_prompt(question, chunks)
    assert question.strip() in result["user_prompt"]


@given(chunks=st.lists(chunk_strategy, min_size=1, max_size=5))
@hyp_settings(max_examples=50, deadline=5000)
def test_property_all_chunk_texts_in_user_prompt(chunks):
    """
    Property 21 / Req 9.5: For any list of retrieved chunks, every chunk's
    text_chunk must appear in the user_prompt.

    **Validates: Requirements 9.5, 10.4**
    """
    a = RAGAgent.__new__(RAGAgent)
    a.embedding_model = None
    result = a.build_rag_prompt("What is in my records?", chunks)
    for chunk in chunks:
        assert chunk["text_chunk"] in result["user_prompt"]


@given(chunks=st.lists(chunk_strategy, min_size=1, max_size=5))
@hyp_settings(max_examples=50, deadline=5000)
def test_property_all_report_ids_in_user_prompt(chunks):
    """
    Property 21 / Req 10.4: Source report metadata (report_id) must be included
    in the user_prompt for citation purposes.

    **Validates: Requirements 10.4**
    """
    a = RAGAgent.__new__(RAGAgent)
    a.embedding_model = None
    result = a.build_rag_prompt("What is in my records?", chunks)
    for chunk in chunks:
        assert chunk["report_id"] in result["user_prompt"]


@given(
    question=question_strategy,
    chunks=st.lists(chunk_strategy, min_size=0, max_size=5),
)
@hyp_settings(max_examples=50, deadline=5000)
def test_property_generation_config_always_correct(question, chunks):
    """
    Property 40 / Req 20.3, 20.4: For any inputs, generation_config must always
    have temperature=0.3 and max_output_tokens=500.

    **Validates: Requirements 20.3, 20.4**
    """
    a = RAGAgent.__new__(RAGAgent)
    a.embedding_model = None
    result = a.build_rag_prompt(question, chunks)
    assert result["generation_config"]["temperature"] == 0.3
    assert result["generation_config"]["max_output_tokens"] == 500
