"""
Tests for grounding score calculation in CriticAgent (Task 9.3)

Validates: Requirement 12 (Hallucination Detection)
"""
import pytest
import asyncio
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from app.agents.critic_agent import CriticAgent, calculate_grounding_score

# ---------------------------------------------------------------------------
# Unit tests – specific examples
# ---------------------------------------------------------------------------

class TestCalculateGroundingScore:

    def test_empty_response_returns_zero(self):
        assert calculate_grounding_score("", ["some source text"]) == 0.0

    def test_empty_source_chunks_returns_zero(self):
        assert calculate_grounding_score("some response text", []) == 0.0

    def test_both_empty_returns_zero(self):
        assert calculate_grounding_score("", []) == 0.0

    def test_fully_grounded_response_returns_high_score(self):
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        score = calculate_grounding_score(response, source)
        assert score >= 0.8

    def test_unrelated_response_returns_low_score(self):
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        score = calculate_grounding_score(response, source)
        assert score < 0.8

    def test_score_is_between_zero_and_one(self):
        source = ["patient has elevated cholesterol levels"]
        response = "the cholesterol reading indicates elevated levels in patient"
        score = calculate_grounding_score(response, source)
        assert 0.0 <= score <= 1.0

    def test_multiple_source_chunks(self):
        chunks = [
            "hemoglobin was 14 grams",
            "blood pressure 120 over 80",
            "cholesterol levels normal",
        ]
        response = "hemoglobin was 14 grams and blood pressure 120 over 80"
        score = calculate_grounding_score(response, chunks)
        assert score >= 0.8

    def test_stopwords_only_response(self):
        # A response made entirely of stopwords should return 0.0 (no content tokens)
        score = calculate_grounding_score("the and or but", ["some real content here"])
        assert score == 0.0


# ---------------------------------------------------------------------------
# Property-based tests – Property 26
# ---------------------------------------------------------------------------

_text_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
    min_size=1,
    max_size=200,
)
_chunks_strategy = st.lists(
    st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
        min_size=1,
        max_size=200,
    ),
    min_size=1,
    max_size=5,
)


@given(response=_text_strategy, source_chunks=_chunks_strategy)
@hyp_settings(max_examples=200, deadline=5000)
def test_property_grounding_score_always_in_range(response, source_chunks):
    """
    Property 26: For any response and source_chunks, grounding score is always in [0.0, 1.0].

    **Validates: Requirements 12.3**
    """
    score = calculate_grounding_score(response, source_chunks)
    assert 0.0 <= score <= 1.0, f"Score {score} out of range for response={response!r}"


@given(words=st.lists(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=4, max_size=12),
    min_size=3,
    max_size=10,
))
@hyp_settings(max_examples=100, deadline=5000)
def test_property_fully_grounded_response_scores_high(words):
    """
    Property 26: For any response where all content words appear in source chunks,
    the grounding score should be >= 0.8.

    **Validates: Requirements 12.3**
    """
    # Build response and source from the same word list (excluding stopwords)
    from app.agents.critic_agent import _STOPWORDS
    content_words = [w for w in words if w not in _STOPWORDS]
    if not content_words:
        return  # skip degenerate case

    response = " ".join(content_words)
    source_chunks = [" ".join(content_words)]
    score = calculate_grounding_score(response, source_chunks)
    assert score >= 0.8, (
        f"Expected score >= 0.8 when response words all appear in source. "
        f"score={score}, words={content_words}"
    )


@given(
    response=st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
        min_size=5,
        max_size=100,
    ),
    source_chunks=st.lists(
        st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
            min_size=5,
            max_size=100,
        ),
        min_size=1,
        max_size=3,
    ),
)
@hyp_settings(max_examples=100, deadline=10000)
def test_property_validate_response_rejects_low_grounding(response, source_chunks):
    """
    Property 26: validate_response returns the safe disclaimer when grounding score < 0.8.

    **Validates: Requirements 12.4**
    """
    score = calculate_grounding_score(response, source_chunks)
    if score >= 0.8:
        return  # only test the rejection path

    agent = CriticAgent()
    result = asyncio.run(
        agent.validate_response(response, source_chunks, "test question")
    )
    assert "I'm sorry" in result or "cannot" in result, (
        f"Expected disclaimer for low grounding score={score:.4f}, got: {result!r}"
    )


# ---------------------------------------------------------------------------
# Task 9.4: Response validation logic tests (reject if grounding < 0.8)
# ---------------------------------------------------------------------------

class TestValidateResponseGrounding:
    """Tests for validate_response grounding rejection logic (Task 9.4)."""

    def test_low_grounding_returns_disclaimer(self):
        """validate_response must return disclaimer when grounding score < 0.8."""
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        result = asyncio.run(agent.validate_response(response, source, "test question"))
        assert "I'm sorry" in result or "cannot" in result

    def test_high_grounding_returns_original_response(self):
        """validate_response must return original response when grounding score >= 0.8."""
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        result = asyncio.run(agent.validate_response(response, source, "what is my hemoglobin?"))
        assert result == response

    def test_empty_source_chunks_returns_disclaimer(self):
        """validate_response with no source chunks (score=0.0) must return disclaimer."""
        agent = CriticAgent()
        result = asyncio.run(agent.validate_response("some response text", [], "question"))
        assert "I'm sorry" in result or "cannot" in result

    def test_hallucination_event_logged(self, caplog):
        """validate_response must log a hallucination_detected event when grounding < 0.8."""
        import logging
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "test question"))
        assert any("hallucination_detected" in record.message for record in caplog.records)

    def test_no_hallucination_log_when_grounding_passes(self, caplog):
        """No hallucination_detected log when grounding score >= 0.8."""
        import logging
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "hemoglobin question"))
        assert not any("hallucination_detected" in record.message for record in caplog.records)


@given(
    response=st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
        min_size=5,
        max_size=100,
    ),
    source_chunks=st.lists(
        st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
            min_size=5,
            max_size=100,
        ),
        min_size=1,
        max_size=3,
    ),
)
@hyp_settings(max_examples=100, deadline=10000)
def test_property_validate_response_logs_hallucination_event(response, source_chunks):
    """
    Property 27: For any response with grounding score < 0.8, validate_response
    must log a hallucination_detected event for monitoring.

    **Validates: Requirements 12.6**
    """
    import logging

    score = calculate_grounding_score(response, source_chunks)
    if score >= 0.8:
        return  # only test the low-grounding path

    agent = CriticAgent()
    log_records = []

    class CapturingHandler(logging.Handler):
        def emit(self, record):
            log_records.append(self.format(record))

    handler = CapturingHandler()
    critic_logger = logging.getLogger("app.agents.critic_agent")
    critic_logger.addHandler(handler)
    try:
        asyncio.run(agent.validate_response(response, source_chunks, "test question"))
    finally:
        critic_logger.removeHandler(handler)

    assert any("hallucination_detected" in msg for msg in log_records), (
        f"Expected hallucination_detected log for grounding score={score:.4f}. "
        f"Got log records: {log_records}"
    )
