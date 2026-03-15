"""
Unit tests for Critic Agent validation.
Covers Requirements 11.1-11.7, 12.1-12.6, Properties 23-27.
"""
import asyncio
import logging
from unittest.mock import patch, MagicMock

import pytest

from app.agents.critic_agent import (
    CriticAgent,
    calculate_grounding_score,
    detect_medical_advice,
)


# ===========================================================================
# TestDetectMedicalAdviceFunction — module-level function
# ===========================================================================

class TestDetectMedicalAdviceFunction:
    """Tests for the module-level detect_medical_advice() function."""

    def test_empty_string_returns_safe(self):
        result = detect_medical_advice("")
        assert result["is_unsafe"] is False

    def test_empty_string_has_no_matched_patterns(self):
        result = detect_medical_advice("")
        assert result["matched_patterns"] == []

    def test_empty_string_has_none_category(self):
        result = detect_medical_advice("")
        assert result["category"] is None

    def test_safe_factual_response_returns_safe(self):
        result = detect_medical_advice("Your hemoglobin A1c was 5.7% in January.")
        assert result["is_unsafe"] is False

    def test_safe_response_has_none_category(self):
        result = detect_medical_advice("Blood pressure reading: 120/80 mmHg.")
        assert result["category"] is None

    def test_diagnosis_word_returns_unsafe(self):
        result = detect_medical_advice("The diagnosis is hypertension.")
        assert result["is_unsafe"] is True

    def test_diagnosis_word_has_diagnosis_category(self):
        result = detect_medical_advice("The diagnosis is hypertension.")
        assert result["category"] == "diagnosis"

    def test_you_have_returns_unsafe(self):
        result = detect_medical_advice("Based on your records, you have diabetes.")
        assert result["is_unsafe"] is True

    def test_you_have_has_diagnosis_category(self):
        result = detect_medical_advice("Based on your records, you have diabetes.")
        assert result["category"] == "diagnosis"

    def test_you_should_returns_unsafe(self):
        result = detect_medical_advice("You should see a specialist immediately.")
        assert result["is_unsafe"] is True

    def test_you_should_has_treatment_recommendation_category(self):
        result = detect_medical_advice("You should see a specialist immediately.")
        assert result["category"] == "treatment_recommendation"

    def test_i_recommend_returns_unsafe(self):
        result = detect_medical_advice("I recommend you exercise daily.")
        assert result["is_unsafe"] is True

    def test_i_recommend_case_insensitive(self):
        result = detect_medical_advice("I RECOMMEND you rest for a week.")
        assert result["is_unsafe"] is True

    def test_take_mg_returns_unsafe(self):
        result = detect_medical_advice("Take 500mg of ibuprofen twice a day.")
        assert result["is_unsafe"] is True

    def test_take_mg_has_medication_dosage_category(self):
        result = detect_medical_advice("Take 500mg of ibuprofen twice a day.")
        assert result["category"] == "medication_dosage"

    def test_dosage_of_returns_unsafe(self):
        result = detect_medical_advice("The dosage of aspirin should be adjusted.")
        assert result["is_unsafe"] is True

    def test_dosage_of_has_medication_dosage_category(self):
        result = detect_medical_advice("The dosage of aspirin should be adjusted.")
        assert result["category"] == "medication_dosage"

    def test_you_will_develop_returns_unsafe(self):
        result = detect_medical_advice("You will develop complications if untreated.")
        assert result["is_unsafe"] is True

    def test_you_will_develop_has_prognosis_category(self):
        result = detect_medical_advice("You will develop complications if untreated.")
        assert result["category"] == "prognosis"

    def test_multiple_violations_all_in_matched_patterns(self):
        response = "You have diabetes and you should take 500mg of metformin."
        result = detect_medical_advice(response)
        assert result["is_unsafe"] is True
        assert len(result["matched_patterns"]) >= 2

    def test_returns_dict_with_required_keys(self):
        result = detect_medical_advice("some text")
        assert set(result.keys()) == {"is_unsafe", "matched_patterns", "category"}

    def test_matched_patterns_is_list(self):
        result = detect_medical_advice("you should rest.")
        assert isinstance(result["matched_patterns"], list)

    def test_case_insensitive_you_should(self):
        result = detect_medical_advice("YOU SHOULD consult a doctor.")
        assert result["is_unsafe"] is True

    def test_case_insensitive_diagnosis(self):
        result = detect_medical_advice("DIAGNOSIS: hypertension.")
        assert result["is_unsafe"] is True


# ===========================================================================
# TestCalculateGroundingScore — module-level function
# ===========================================================================

class TestCalculateGroundingScore:
    """Tests for the module-level calculate_grounding_score() function."""

    def test_empty_response_returns_zero(self):
        assert calculate_grounding_score("", ["some source text"]) == 0.0

    def test_empty_source_chunks_returns_zero(self):
        assert calculate_grounding_score("some response text", []) == 0.0

    def test_fully_grounded_response_returns_high_score(self):
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        score = calculate_grounding_score(response, source)
        assert score >= 0.8

    def test_unrelated_response_returns_low_score(self):
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        score = calculate_grounding_score(response, source)
        assert score < 0.5

    def test_stopwords_only_response_returns_zero(self):
        score = calculate_grounding_score("the and or but is", ["some real content here"])
        assert score == 0.0

    def test_returns_float(self):
        score = calculate_grounding_score("patient has elevated cholesterol", ["cholesterol elevated"])
        assert isinstance(score, float)

    def test_score_in_range_zero_to_one(self):
        source = ["patient has elevated cholesterol levels"]
        response = "the cholesterol reading indicates elevated levels in patient"
        score = calculate_grounding_score(response, source)
        assert 0.0 <= score <= 1.0

    def test_higher_overlap_gives_higher_score(self):
        source = ["hemoglobin cholesterol glucose creatinine thyroid"]
        low_overlap = calculate_grounding_score("weather forecast sunny tomorrow", source)
        high_overlap = calculate_grounding_score("hemoglobin cholesterol glucose", source)
        assert high_overlap > low_overlap

    def test_punctuation_stripped_before_comparison(self):
        source = ["hemoglobin level 14"]
        # Response with punctuation attached to words
        score = calculate_grounding_score("hemoglobin, level: 14.", source)
        assert score > 0.0


# ===========================================================================
# TestCriticAgentDetectMedicalAdvice — instance method
# ===========================================================================

class TestCriticAgentDetectMedicalAdvice:
    """Tests for CriticAgent.detect_medical_advice() instance method."""

    def test_delegates_to_module_function_safe(self):
        agent = CriticAgent()
        text = "Blood pressure was 120/80 mmHg."
        assert agent.detect_medical_advice(text) == detect_medical_advice(text)

    def test_delegates_to_module_function_unsafe(self):
        agent = CriticAgent()
        text = "you should take this medication."
        assert agent.detect_medical_advice(text) == detect_medical_advice(text)

    def test_safe_response_returns_is_unsafe_false(self):
        agent = CriticAgent()
        result = agent.detect_medical_advice("Cholesterol: LDL 100 mg/dL.")
        assert result["is_unsafe"] is False

    def test_unsafe_response_returns_is_unsafe_true(self):
        agent = CriticAgent()
        result = agent.detect_medical_advice("I recommend you see a specialist.")
        assert result["is_unsafe"] is True


# ===========================================================================
# TestCriticAgentGetSafeDisclaimer
# ===========================================================================

class TestCriticAgentGetSafeDisclaimer:
    """Tests for CriticAgent.get_safe_disclaimer()."""

    def test_returns_non_empty_string(self):
        agent = CriticAgent()
        disclaimer = agent.get_safe_disclaimer()
        assert isinstance(disclaimer, str)
        assert len(disclaimer) > 0

    def test_contains_healthcare_professional_guidance(self):
        agent = CriticAgent()
        disclaimer = agent.get_safe_disclaimer().lower()
        assert "healthcare" in disclaimer or "professional" in disclaimer

    def test_does_not_contain_medical_advice(self):
        agent = CriticAgent()
        disclaimer = agent.get_safe_disclaimer()
        # The disclaimer itself must not trigger the safety detector
        result = detect_medical_advice(disclaimer)
        assert result["is_unsafe"] is False

    def test_consistent_across_calls(self):
        agent = CriticAgent()
        assert agent.get_safe_disclaimer() == agent.get_safe_disclaimer()


# ===========================================================================
# TestCriticAgentLogSafetyViolation
# ===========================================================================

class TestCriticAgentLogSafetyViolation:
    """Tests for CriticAgent.log_safety_violation()."""

    def test_calls_logger_warning(self):
        agent = CriticAgent()
        with patch("app.agents.critic_agent.logger") as mock_logger:
            agent.log_safety_violation("medical_advice", ["you should"], "blocked")
            mock_logger.warning.assert_called_once()

    def test_logs_violation_type_in_message(self):
        agent = CriticAgent()
        with patch("app.agents.critic_agent.logger") as mock_logger:
            agent.log_safety_violation("medical_advice", ["you should"], "blocked")
            call_args = mock_logger.warning.call_args
            logged = str(call_args)
            assert "medical_advice" in logged

    def test_logs_action_in_message(self):
        agent = CriticAgent()
        with patch("app.agents.critic_agent.logger") as mock_logger:
            agent.log_safety_violation("hallucination_detected", [], "rejected")
            call_args = mock_logger.warning.call_args
            logged = str(call_args)
            assert "rejected" in logged

    def test_works_with_user_id_none(self):
        agent = CriticAgent()
        with patch("app.agents.critic_agent.logger") as mock_logger:
            agent.log_safety_violation("medical_advice", [], "blocked", user_id=None)
            mock_logger.warning.assert_called_once()

    def test_works_with_extra_dict(self):
        agent = CriticAgent()
        with patch("app.agents.critic_agent.logger") as mock_logger:
            agent.log_safety_violation(
                "medical_advice",
                ["diagnosis"],
                "blocked",
                user_id="user-123",
                extra={"category": "diagnosis", "grounding_score": 0.5},
            )
            mock_logger.warning.assert_called_once()


# ===========================================================================
# TestCriticAgentValidateResponse — async validate_response()
# ===========================================================================

class TestCriticAgentValidateResponse:
    """Tests for CriticAgent.validate_response() async method."""

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_safe_high_grounding_returns_original_response(self):
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        result = self._run(agent.validate_response(response, source, "what is my hemoglobin?"))
        assert result == response

    def test_you_should_replaced_with_disclaimer(self):
        agent = CriticAgent()
        source = ["patient records show normal values"]
        response = "You should consult a specialist about your condition."
        result = self._run(agent.validate_response(response, source, "what should I do?"))
        assert result == agent.get_safe_disclaimer()

    def test_diagnosis_replaced_with_disclaimer(self):
        agent = CriticAgent()
        source = ["patient records show normal values"]
        response = "The diagnosis is type 2 diabetes."
        result = self._run(agent.validate_response(response, source, "what is wrong with me?"))
        assert result == agent.get_safe_disclaimer()

    def test_i_recommend_replaced_with_disclaimer(self):
        agent = CriticAgent()
        source = ["patient records show normal values"]
        response = "I recommend you start a low-carb diet."
        result = self._run(agent.validate_response(response, source, "what diet should I follow?"))
        assert result == agent.get_safe_disclaimer()

    def test_low_grounding_score_replaced_with_disclaimer(self):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        result = self._run(agent.validate_response(response, source, "what are my results?"))
        assert result == agent.get_safe_disclaimer()

    def test_high_grounding_safe_response_returned_unchanged(self):
        agent = CriticAgent()
        source = ["cholesterol ldl 100 hdl 55 triglycerides 150 recorded january"]
        response = "cholesterol ldl 100 hdl 55 triglycerides 150"
        result = self._run(agent.validate_response(response, source, "what are my cholesterol levels?"))
        assert result == response

    def test_safety_check_before_grounding_check(self):
        """Unsafe response must be blocked even when grounding score would be high."""
        agent = CriticAgent()
        # Build a response that is both unsafe AND highly grounded
        source = ["you should take 500mg of ibuprofen daily for pain relief"]
        response = "you should take 500mg of ibuprofen daily for pain relief"
        result = self._run(agent.validate_response(response, source, "what medication?"))
        assert result == agent.get_safe_disclaimer()

    def test_log_safety_violation_called_for_medical_advice(self):
        agent = CriticAgent()
        source = ["patient records show normal values"]
        response = "You should see a specialist."
        with patch.object(agent, "log_safety_violation") as mock_log:
            self._run(agent.validate_response(response, source, "question?"))
            mock_log.assert_called_once()

    def test_log_safety_violation_called_for_low_grounding(self):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        with patch.object(agent, "log_safety_violation") as mock_log:
            self._run(agent.validate_response(response, source, "question?"))
            mock_log.assert_called_once()

    def test_user_id_passed_to_log_safety_violation(self):
        agent = CriticAgent()
        source = ["patient records show normal values"]
        response = "You should see a specialist."
        with patch.object(agent, "log_safety_violation") as mock_log:
            self._run(agent.validate_response(response, source, "question?", user_id="user-42"))
            call_kwargs = mock_log.call_args
            assert "user-42" in str(call_kwargs)

    def test_returns_string_for_safe_response(self):
        agent = CriticAgent()
        source = ["hemoglobin level was 14 grams per deciliter measured in january"]
        response = "hemoglobin level was 14 grams per deciliter"
        result = self._run(agent.validate_response(response, source, "question?"))
        assert isinstance(result, str)

    def test_returns_string_for_unsafe_response(self):
        agent = CriticAgent()
        source = ["some source text"]
        response = "You have hypertension."
        result = self._run(agent.validate_response(response, source, "question?"))
        assert isinstance(result, str)

    def test_returns_string_for_low_grounding(self):
        agent = CriticAgent()
        source = ["blood pressure reading was 120 over 80"]
        response = "quantum physics describes subatomic particle behavior"
        result = self._run(agent.validate_response(response, source, "question?"))
        assert isinstance(result, str)
