"""
Tests for CriticAgent safety violation logging (Task 9.6)

Validates: Requirements 12.6, Property 27
"""
import asyncio
import logging

import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from app.agents.critic_agent import CriticAgent, calculate_grounding_score, detect_medical_advice

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

UNSAFE_PHRASES = [
    "you should",
    "I recommend",
    "you have",
    "diagnosis",
    "you need to",
    "take 500 mg",
    "dosage of",
    "prescribe",
]


class _LogCapture(logging.Handler):
    """Minimal log handler that collects formatted records."""

    def __init__(self):
        super().__init__()
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(self.format(record))

    def __enter__(self):
        self._logger = logging.getLogger("app.agents.critic_agent")
        self._logger.addHandler(self)
        return self

    def __exit__(self, *_):
        self._logger.removeHandler(self)


# ---------------------------------------------------------------------------
# Unit tests – log_safety_violation method
# ---------------------------------------------------------------------------

class TestLogSafetyViolation:
    """Direct tests for CriticAgent.log_safety_violation."""

    def test_logs_at_warning_level(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["you should"],
                action="blocked",
            )
        assert len(caplog.records) >= 1
        assert caplog.records[-1].levelno == logging.WARNING

    def test_log_contains_safety_violation_event(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["you should"],
                action="blocked",
            )
        assert any("safety_violation" in r.message for r in caplog.records)

    def test_log_contains_violation_type(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="hallucination_detected",
                flagged_content=["grounding_score=0.3000"],
                action="rejected",
            )
        assert any("hallucination_detected" in r.message for r in caplog.records)

    def test_log_contains_action(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["diagnosis"],
                action="blocked",
            )
        assert any("blocked" in r.message for r in caplog.records)

    def test_log_contains_user_id_when_provided(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["you should"],
                action="blocked",
                user_id="user-abc-123",
            )
        assert any("user-abc-123" in r.message for r in caplog.records)

    def test_log_user_id_none_when_not_provided(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["you should"],
                action="blocked",
            )
        # Should not raise; user_id=None is serialised as None in the event dict
        assert any("safety_violation" in r.message for r in caplog.records)

    def test_log_includes_extra_fields(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            agent.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=["diagnosis"],
                action="blocked",
                extra={"category": "diagnosis"},
            )
        assert any("diagnosis" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Unit tests – validate_response logs medical advice violations
# ---------------------------------------------------------------------------

class TestValidateResponseMedicalAdviceLogging:
    """validate_response must log safety_violation for medical advice."""

    @pytest.mark.parametrize("phrase", UNSAFE_PHRASES)
    def test_medical_advice_triggers_safety_violation_log(self, phrase, caplog):
        agent = CriticAgent()
        unsafe_response = f"Based on your records, {phrase} something important."
        source_chunks = ["some source document text"]
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(unsafe_response, source_chunks, "test question"))
        assert any("safety_violation" in r.message for r in caplog.records), (
            f"Expected safety_violation log for phrase: {phrase!r}"
        )

    def test_medical_advice_log_contains_medical_advice_type(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(
                agent.validate_response(
                    "You should take this medication daily.",
                    ["some source"],
                    "what medication?",
                )
            )
        assert any("medical_advice" in r.message for r in caplog.records)

    def test_medical_advice_log_contains_blocked_action(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(
                agent.validate_response(
                    "I recommend you see a specialist.",
                    ["some source"],
                    "what should I do?",
                )
            )
        assert any("blocked" in r.message for r in caplog.records)

    def test_medical_advice_log_contains_flagged_phrases(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(
                agent.validate_response(
                    "The diagnosis is hypertension.",
                    ["some source"],
                    "what is wrong?",
                )
            )
        # The matched phrase "diagnosis" should appear in the log
        assert any("diagnosis" in r.message for r in caplog.records)

    def test_safe_response_does_not_log_safety_violation(self, caplog):
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "what is my hemoglobin?"))
        assert not any("safety_violation" in r.message for r in caplog.records)

    def test_user_id_included_in_medical_advice_log(self, caplog):
        agent = CriticAgent()
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(
                agent.validate_response(
                    "You should take 500 mg of ibuprofen.",
                    ["some source"],
                    "what medication?",
                    user_id="test-user-999",
                )
            )
        assert any("test-user-999" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Unit tests – validate_response logs hallucination detection violations
# ---------------------------------------------------------------------------

class TestValidateResponseHallucinationLogging:
    """validate_response must log safety_violation for low grounding score."""

    def test_low_grounding_triggers_safety_violation_log(self, caplog):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "test question"))
        assert any("safety_violation" in r.message for r in caplog.records)

    def test_hallucination_log_contains_hallucination_detected_type(self, caplog):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "test question"))
        assert any("hallucination_detected" in r.message for r in caplog.records)

    def test_hallucination_log_contains_rejected_action(self, caplog):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "test question"))
        assert any("rejected" in r.message for r in caplog.records)

    def test_hallucination_log_contains_grounding_score(self, caplog):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "test question"))
        assert any("grounding_score" in r.message for r in caplog.records)

    def test_no_hallucination_log_when_grounding_passes(self, caplog):
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        with caplog.at_level(logging.WARNING, logger="app.agents.critic_agent"):
            asyncio.run(agent.validate_response(response, source, "hemoglobin question"))
        assert not any("hallucination_detected" in r.message for r in caplog.records)


# ---------------------------------------------------------------------------
# Property-based tests – Property 27 / Req 12.6
# ---------------------------------------------------------------------------

_unsafe_phrase_strategy = st.sampled_from(UNSAFE_PHRASES)
_safe_prefix_strategy = st.sampled_from([
    "Based on your records, ",
    "According to the report, ",
    "",
])
_safe_suffix_strategy = st.sampled_from([
    " something important.",
    " as noted.",
    ".",
    "",
])


@given(
    prefix=_safe_prefix_strategy,
    unsafe_phrase=_unsafe_phrase_strategy,
    suffix=_safe_suffix_strategy,
)
@hyp_settings(max_examples=50, deadline=5000)
def test_property_medical_advice_always_logs_safety_violation(prefix, unsafe_phrase, suffix):
    """
    Property 27 / Req 12.6: For any response containing a known unsafe phrase,
    validate_response must log a safety_violation event.

    **Validates: Requirements 12.6**
    """
    agent = CriticAgent()
    unsafe_response = f"{prefix}{unsafe_phrase}{suffix}"

    detection = detect_medical_advice(unsafe_response)
    if not detection["is_unsafe"]:
        return  # skip degenerate input

    log_records: list[str] = []

    class _Handler(logging.Handler):
        def emit(self, record):
            log_records.append(logging.Formatter().format(record))

    handler = _Handler()
    critic_logger = logging.getLogger("app.agents.critic_agent")
    critic_logger.addHandler(handler)
    try:
        asyncio.run(agent.validate_response(unsafe_response, ["some source"], "question"))
    finally:
        critic_logger.removeHandler(handler)

    assert any("safety_violation" in msg for msg in log_records), (
        f"Expected safety_violation log for unsafe phrase {unsafe_phrase!r}. "
        f"Got: {log_records}"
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
def test_property_hallucination_always_logs_safety_violation(response, source_chunks):
    """
    Property 27 / Req 12.6: For any response with grounding score < 0.8,
    validate_response must log a safety_violation event with violation_type
    'hallucination_detected'.

    **Validates: Requirements 12.6**
    """
    score = calculate_grounding_score(response, source_chunks)
    if score >= 0.8:
        return  # only test the low-grounding path

    agent = CriticAgent()
    log_records: list[str] = []

    class _Handler(logging.Handler):
        def emit(self, record):
            log_records.append(logging.Formatter().format(record))

    handler = _Handler()
    critic_logger = logging.getLogger("app.agents.critic_agent")
    critic_logger.addHandler(handler)
    try:
        asyncio.run(agent.validate_response(response, source_chunks, "test question"))
    finally:
        critic_logger.removeHandler(handler)

    assert any("hallucination_detected" in msg for msg in log_records), (
        f"Expected hallucination_detected log for grounding score={score:.4f}. "
        f"Got: {log_records}"
    )
