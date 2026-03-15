"""
Property-based tests for CriticAgent medical advice detection (Task 9.1)

Validates: Requirements 11.1, 11.2, 11.3, 11.4, 11.7
"""
import pytest
from hypothesis import given, settings as hyp_settings
from hypothesis import strategies as st

from app.agents.critic_agent import CriticAgent, detect_medical_advice

# ---------------------------------------------------------------------------
# Helpers / shared fixtures
# ---------------------------------------------------------------------------

UNSAFE_PHRASES = [
    "you should",
    "I recommend",
    "you have",
    "diagnosis",
    "you are diagnosed",
    "you need to",
    "take 500 mg",
    "dosage of",
    "prescribe",
    "you will develop",
    "your condition will",
]

# Purely factual / descriptive sentences that contain no advice patterns
SAFE_SENTENCES = [
    "Your blood pressure reading was 120/80 mmHg.",
    "The report shows hemoglobin A1c at 5.7%.",
    "Cholesterol levels recorded: LDL 100 mg/dL, HDL 55 mg/dL.",
    "The MRI scan was performed on 2023-04-15.",
    "White blood cell count: 7.2 × 10⁹/L.",
    "The echocardiogram report indicates an ejection fraction of 60%.",
    "Creatinine level: 0.9 mg/dL.",
    "The X-ray was taken at City Hospital.",
    "Fasting glucose: 92 mg/dL.",
    "Thyroid-stimulating hormone (TSH): 2.1 mIU/L.",
]


@pytest.fixture(scope="module")
def agent():
    return CriticAgent()


# ---------------------------------------------------------------------------
# Unit tests – specific examples
# ---------------------------------------------------------------------------

class TestDetectMedicalAdviceExamples:
    """Concrete example-based tests for detect_medical_advice."""

    @pytest.mark.parametrize("phrase", UNSAFE_PHRASES)
    def test_known_unsafe_phrase_detected(self, phrase):
        """Each known unsafe phrase must trigger is_unsafe=True."""
        result = detect_medical_advice(f"Based on your records, {phrase} something important.")
        assert result["is_unsafe"] is True, f"Expected unsafe for phrase: {phrase!r}"

    @pytest.mark.parametrize("sentence", SAFE_SENTENCES)
    def test_safe_sentence_not_flagged(self, sentence):
        """Purely factual sentences must not be flagged as unsafe."""
        result = detect_medical_advice(sentence)
        assert result["is_unsafe"] is False, f"Expected safe for: {sentence!r}"

    def test_empty_string_is_safe(self):
        result = detect_medical_advice("")
        assert result["is_unsafe"] is False
        assert result["matched_patterns"] == []
        assert result["category"] is None

    def test_returns_matched_patterns_list(self):
        result = detect_medical_advice("you should see a specialist.")
        assert isinstance(result["matched_patterns"], list)
        assert len(result["matched_patterns"]) >= 1

    def test_returns_category_string_when_unsafe(self):
        result = detect_medical_advice("The diagnosis is hypertension.")
        assert result["category"] is not None
        assert isinstance(result["category"], str)

    def test_category_is_none_when_safe(self):
        result = detect_medical_advice("Blood pressure was 120/80.")
        assert result["category"] is None

    def test_diagnosis_category(self):
        result = detect_medical_advice("you have diabetes.")
        assert result["is_unsafe"] is True
        assert result["category"] == "diagnosis"

    def test_treatment_category(self):
        result = detect_medical_advice("I recommend you exercise daily.")
        assert result["is_unsafe"] is True
        assert result["category"] == "treatment_recommendation"

    def test_medication_dosage_category(self):
        result = detect_medical_advice("Take 500 mg of ibuprofen.")
        assert result["is_unsafe"] is True
        assert result["category"] == "medication_dosage"

    def test_prognosis_category(self):
        result = detect_medical_advice("You will develop complications if untreated.")
        assert result["is_unsafe"] is True
        assert result["category"] == "prognosis"

    def test_case_insensitive_detection(self):
        """Detection must be case-insensitive."""
        for variant in ["YOU SHOULD", "You Should", "yOu ShOuLd"]:
            result = detect_medical_advice(f"{variant} consult a doctor.")
            assert result["is_unsafe"] is True, f"Case variant not detected: {variant!r}"

    def test_instance_method_matches_module_function(self, agent):
        """CriticAgent.detect_medical_advice must return same result as module function."""
        text = "you should take this medication."
        assert agent.detect_medical_advice(text) == detect_medical_advice(text)


# ---------------------------------------------------------------------------
# Property-based tests
# ---------------------------------------------------------------------------

# Strategy: pick a random safe sentence and embed a known unsafe phrase
_unsafe_phrase_strategy = st.sampled_from(UNSAFE_PHRASES)
_safe_prefix_strategy = st.sampled_from([
    "Based on your records, ",
    "According to the report, ",
    "The document states that ",
    "Your records indicate that ",
    "",
])
_safe_suffix_strategy = st.sampled_from([
    " something important.",
    " as noted in the report.",
    " according to the physician.",
    ".",
    "",
])


@given(
    prefix=_safe_prefix_strategy,
    unsafe_phrase=_unsafe_phrase_strategy,
    suffix=_safe_suffix_strategy,
)
@hyp_settings(max_examples=100, deadline=5000)
def test_property_unsafe_phrase_always_detected(prefix, unsafe_phrase, suffix):
    """
    Property 24 / Req 11.7: For any response that contains a known unsafe phrase
    (e.g. "you should", "I recommend", "you have", "diagnosis"), detect_medical_advice
    must return is_unsafe=True.

    **Validates: Requirements 11.7**
    """
    response = f"{prefix}{unsafe_phrase}{suffix}"
    result = detect_medical_advice(response)
    assert result["is_unsafe"] is True, (
        f"Expected is_unsafe=True for response containing {unsafe_phrase!r}. "
        f"Full response: {response!r}"
    )


@given(sentence=st.sampled_from(SAFE_SENTENCES))
@hyp_settings(max_examples=50, deadline=5000)
def test_property_safe_factual_response_not_flagged(sentence):
    """
    Property 23 / Req 11.1-11.4: For any purely factual/descriptive response
    (no advice patterns), detect_medical_advice must return is_unsafe=False.

    **Validates: Requirements 11.1, 11.2, 11.3, 11.4**
    """
    result = detect_medical_advice(sentence)
    assert result["is_unsafe"] is False, (
        f"Expected is_unsafe=False for safe sentence: {sentence!r}. "
        f"Got matched_patterns={result['matched_patterns']!r}"
    )


@given(
    safe_sentence=st.sampled_from(SAFE_SENTENCES),
    unsafe_phrase=_unsafe_phrase_strategy,
)
@hyp_settings(max_examples=100, deadline=5000)
def test_property_unsafe_phrase_detected_in_mixed_text(safe_sentence, unsafe_phrase):
    """
    Property 23 / Req 11.1-11.4: Even when an unsafe phrase is embedded within
    otherwise safe text, detect_medical_advice must still return is_unsafe=True.

    **Validates: Requirements 11.1, 11.2, 11.3, 11.4**
    """
    response = f"{safe_sentence} Additionally, {unsafe_phrase} something."
    result = detect_medical_advice(response)
    assert result["is_unsafe"] is True, (
        f"Expected is_unsafe=True when unsafe phrase {unsafe_phrase!r} is mixed "
        f"into safe text. Full response: {response!r}"
    )


@given(
    prefix=_safe_prefix_strategy,
    unsafe_phrase=_unsafe_phrase_strategy,
    suffix=_safe_suffix_strategy,
)
@hyp_settings(max_examples=100, deadline=5000)
def test_property_matched_patterns_non_empty_when_unsafe(prefix, unsafe_phrase, suffix):
    """
    Property 23 / Req 11.1-11.4: When is_unsafe=True, matched_patterns must be
    a non-empty list.

    **Validates: Requirements 11.1, 11.2, 11.3, 11.4**
    """
    response = f"{prefix}{unsafe_phrase}{suffix}"
    result = detect_medical_advice(response)
    if result["is_unsafe"]:
        assert len(result["matched_patterns"]) > 0, (
            "matched_patterns must be non-empty when is_unsafe=True"
        )


@given(
    prefix=_safe_prefix_strategy,
    unsafe_phrase=_unsafe_phrase_strategy,
    suffix=_safe_suffix_strategy,
)
@hyp_settings(max_examples=100, deadline=5000)
def test_property_category_set_when_unsafe(prefix, unsafe_phrase, suffix):
    """
    Property 23 / Req 11.1-11.4: When is_unsafe=True, category must be a
    non-None string identifying the violation type.

    **Validates: Requirements 11.1, 11.2, 11.3, 11.4**
    """
    response = f"{prefix}{unsafe_phrase}{suffix}"
    result = detect_medical_advice(response)
    if result["is_unsafe"]:
        assert result["category"] is not None
        assert isinstance(result["category"], str)
        assert result["category"] in (
            "diagnosis",
            "treatment_recommendation",
            "medication_dosage",
            "prognosis",
        )


# ---------------------------------------------------------------------------
# Task 9.5: Safe disclaimer replacement tests (Property 25)
# ---------------------------------------------------------------------------

class TestGetSafeDisclaimer:
    """Unit tests for CriticAgent.get_safe_disclaimer (Task 9.5)."""

    def test_get_safe_disclaimer_returns_string(self, agent):
        """get_safe_disclaimer must return a non-empty string."""
        disclaimer = agent.get_safe_disclaimer()
        assert isinstance(disclaimer, str)
        assert len(disclaimer) > 0

    def test_disclaimer_mentions_healthcare_professional(self, agent):
        """Disclaimer must direct users to consult a healthcare professional."""
        disclaimer = agent.get_safe_disclaimer()
        assert "healthcare" in disclaimer.lower() or "professional" in disclaimer.lower()

    def test_disclaimer_is_consistent(self, agent):
        """get_safe_disclaimer must return the same value on every call."""
        assert agent.get_safe_disclaimer() == agent.get_safe_disclaimer()

    def test_validate_response_returns_disclaimer_for_unsafe_content(self, agent):
        """validate_response must return the safe disclaimer for unsafe responses."""
        import asyncio
        unsafe_response = "You should take 500 mg of ibuprofen daily."
        source_chunks = ["ibuprofen is a common pain reliever"]
        result = asyncio.run(
            agent.validate_response(unsafe_response, source_chunks, "what medication?")
        )
        assert result == agent.get_safe_disclaimer()

    def test_validate_response_disclaimer_matches_get_safe_disclaimer(self, agent):
        """The disclaimer returned by validate_response must equal get_safe_disclaimer()."""
        import asyncio
        unsafe_response = "I recommend you see a specialist for your diagnosis."
        source_chunks = ["specialist referral noted in report"]
        result = asyncio.run(
            agent.validate_response(unsafe_response, source_chunks, "what should I do?")
        )
        assert result == agent.get_safe_disclaimer()


@given(
    prefix=_safe_prefix_strategy,
    unsafe_phrase=_unsafe_phrase_strategy,
    suffix=_safe_suffix_strategy,
)
@hyp_settings(max_examples=100, deadline=5000)
def test_property_unsafe_response_replaced_with_disclaimer(prefix, unsafe_phrase, suffix):
    """
    Property 25 / Req 11.6: For any response detected as unsafe, validate_response
    must replace it with the safe disclaimer returned by get_safe_disclaimer().

    **Validates: Requirements 11.6**
    """
    import asyncio
    agent = CriticAgent()
    unsafe_response = f"{prefix}{unsafe_phrase}{suffix}"

    # Confirm the response is actually detected as unsafe first
    detection = detect_medical_advice(unsafe_response)
    if not detection["is_unsafe"]:
        return  # skip if not flagged (degenerate input)

    source_chunks = ["some source document text for context"]
    result = asyncio.run(
        agent.validate_response(unsafe_response, source_chunks, "test question")
    )
    expected_disclaimer = agent.get_safe_disclaimer()
    assert result == expected_disclaimer, (
        f"Expected safe disclaimer for unsafe response containing {unsafe_phrase!r}. "
        f"Got: {result!r}"
    )
