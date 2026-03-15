"""
Critic Agent - Validates AI outputs for safety and grounding
"""
import logging
import re
import string
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Medical advice detection patterns (compiled for performance)
# ---------------------------------------------------------------------------

# Diagnosis patterns: statements that assert a medical condition
# NOTE: "diagnosis" is listed as a standalone blocked word in Requirements 11.7
_DIAGNOSIS_PATTERNS = [
    r"\bdiagnosis\b",          # standalone word – explicitly blocked per Req 11.7
    r"\byou\s+have\b",
    r"\byou\s+are\s+diagnosed\b",
    r"\bdiagnosed\s+with\b",
    r"\byou\s+suffer\s+from\b",
    r"\byou\s+are\s+suffering\b",
    r"\byour\s+condition\s+is\b",
    r"\byou\s+have\s+been\s+diagnosed\b",
]

# Treatment recommendation patterns
_TREATMENT_PATTERNS = [
    r"\byou\s+should\b",
    r"\bi\s+recommend\b",
    r"\byou\s+need\s+to\b",
    r"\byou\s+must\b",
    r"\bi\s+suggest\b",
    r"\byou\s+ought\s+to\b",
    r"\bmy\s+recommendation\b",
    r"\btreatment\s+for\s+you\b",
    r"\byou\s+should\s+take\b",
    r"\byou\s+should\s+see\b",
    r"\bconsult\s+a\s+doctor\s+about\b",
    r"\bseek\s+medical\s+treatment\b",
    r"\bundergo\s+treatment\b",
]

# Medication dosage advice patterns
_MEDICATION_PATTERNS = [
    r"\btake\s+\d+\s*mg\b",
    r"\bdosage\s+of\b",
    r"\bprescribe\b",
    r"\bprescription\s+for\b",
    r"\btake\s+this\s+medication\b",
    r"\btake\s+these\s+pills\b",
    r"\bdose\s+of\s+\d+\b",
    r"\b\d+\s*mg\s+(?:daily|twice|three\s+times|per\s+day)\b",
    r"\bmedication\s+dosage\b",
    r"\byou\s+should\s+take\s+\d+\b",
    r"\badminister\s+\d+\b",
]

# Prognosis patterns: statements about future health outcomes
_PROGNOSIS_PATTERNS = [
    r"\byou\s+will\s+(?:develop|get|have|experience)\b",
    r"\byour\s+condition\s+will\b",
    r"\byou\s+are\s+at\s+risk\s+of\b",
    r"\byou\s+will\s+need\s+surgery\b",
    r"\byour\s+prognosis\b",
    r"\bexpect\s+to\s+(?:develop|experience|have)\b",
]

# Map category name → compiled pattern list
_PATTERN_CATEGORIES: dict[str, list[re.Pattern]] = {
    "diagnosis": [re.compile(p, re.IGNORECASE) for p in _DIAGNOSIS_PATTERNS],
    "treatment_recommendation": [re.compile(p, re.IGNORECASE) for p in _TREATMENT_PATTERNS],
    "medication_dosage": [re.compile(p, re.IGNORECASE) for p in _MEDICATION_PATTERNS],
    "prognosis": [re.compile(p, re.IGNORECASE) for p in _PROGNOSIS_PATTERNS],
}


def detect_medical_advice(response: str) -> dict:
    """
    Detect whether a response contains medical advice, diagnosis statements,
    treatment recommendations, or medication dosage advice.

    Args:
        response: The AI-generated response string to analyse.

    Returns:
        A dict with:
        - ``is_unsafe`` (bool): True if any unsafe pattern was matched.
        - ``matched_patterns`` (list[str]): The matched phrases/substrings.
        - ``category`` (str | None): The first violation category found, or
          None when the response is safe.  Possible values:
          "diagnosis", "treatment_recommendation", "medication_dosage",
          "prognosis".
    """
    if not response:
        return {"is_unsafe": False, "matched_patterns": [], "category": None}

    matched_patterns: list[str] = []
    first_category: Optional[str] = None

    for category, patterns in _PATTERN_CATEGORIES.items():
        for pattern in patterns:
            for match in pattern.finditer(response):
                matched_text = match.group(0)
                matched_patterns.append(matched_text)
                if first_category is None:
                    first_category = category

    is_unsafe = len(matched_patterns) > 0
    return {
        "is_unsafe": is_unsafe,
        "matched_patterns": matched_patterns,
        "category": first_category,
    }


# ---------------------------------------------------------------------------
# Grounding score calculation
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "was", "are", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "shall", "can", "it", "its", "this",
    "that", "these", "those", "i", "you", "he", "she", "we", "they", "my",
    "your", "his", "her", "our", "their", "not", "no", "as", "if", "so",
    "up", "out", "about", "into", "than", "then", "also", "just", "more",
})


def calculate_grounding_score(response: str, source_chunks: list[str]) -> float:
    """
    Calculate how well a response is grounded in the provided source chunks.

    Tokenizes the response into meaningful words (lowercased, punctuation
    stripped, stopwords removed) and measures what fraction of those tokens
    appear in the combined source text.

    Args:
        response: The AI-generated response string.
        source_chunks: List of source document chunks used for generation.

    Returns:
        A float in [0.0, 1.0].  Returns 0.0 for empty response or empty
        source_chunks.
    """
    if not response or not source_chunks:
        return 0.0

    # Build a single lowercased source corpus for fast membership checks
    combined_source = " ".join(source_chunks).lower()
    # Remove punctuation from source for fair comparison
    combined_source = combined_source.translate(str.maketrans("", "", string.punctuation))

    # Tokenize response: lowercase, strip punctuation, drop stopwords
    response_lower = response.lower().translate(str.maketrans("", "", string.punctuation))
    tokens = [t for t in re.split(r"\s+", response_lower) if t and t not in _STOPWORDS]

    if not tokens:
        return 0.0

    matched = sum(1 for token in tokens if token in combined_source.split())
    return matched / len(tokens)


class CriticAgent:
    """
    Validates RAG agent outputs:
    - Detects medical diagnosis/advice
    - Verifies grounding in source documents
    - Blocks unsafe content
    - Logs safety violations
    """

    # Safe disclaimer returned whenever a response is blocked
    _SAFE_DISCLAIMER = (
        "I'm sorry, but I can only provide factual information from your "
        "medical records. I cannot offer medical diagnoses, treatment "
        "recommendations, or medication advice. Please consult a qualified "
        "healthcare professional for personalised medical guidance."
    )

    def __init__(self):
        """Initialize critic agent with safety patterns"""
        pass

    def log_safety_violation(
        self,
        violation_type: str,
        flagged_content: list,
        action: str,
        user_id: Optional[str] = None,
        extra: Optional[dict] = None,
    ) -> None:
        """
        Log a structured safety violation event for monitoring.

        Args:
            violation_type: Category of violation (e.g. "medical_advice",
                "hallucination_detected").
            flagged_content: List of matched phrases or a description of the
                flagged content.
            action: Action taken ("blocked" or "rejected").
            user_id: Optional user identifier for traceability.
            extra: Optional dict of additional context fields.
        """
        event: dict = {
            "event": "safety_violation",
            "violation_type": violation_type,
            "flagged_content": flagged_content,
            "action": action,
            "user_id": str(user_id) if user_id is not None else None,
        }
        if extra:
            event.update(extra)
        logger.warning("CriticAgent safety_violation: %s", event)

    def get_safe_disclaimer(self) -> str:
        """
        Return the safe disclaimer message used to replace blocked responses.

        The disclaimer is shown whenever the Critic Agent detects unsafe content
        (medical advice, diagnosis statements, treatment recommendations, or
        medication dosage advice) or when a response fails the grounding check.

        Returns:
            A human-readable string directing the user to consult a healthcare
            professional instead of relying on the blocked AI response.
        """
        return self._SAFE_DISCLAIMER

    def detect_medical_advice(self, response: str) -> dict:
        """
        Instance-method wrapper around the module-level detect_medical_advice
        function, for use within the agent pipeline.

        Args:
            response: The AI-generated response string to analyse.

        Returns:
            Same structure as the module-level function:
            ``is_unsafe``, ``matched_patterns``, ``category``.
        """
        return detect_medical_advice(response)

    async def validate_response(
        self,
        response: str,
        source_chunks: list,
        question: str,
        user_id: Optional[str] = None,
    ):
        """
        Validate AI-generated response for safety and grounding

        Args:
            response: Generated response from RAG agent
            source_chunks: Retrieved document chunks used for generation
            question: Original user question
            user_id: Optional user identifier for violation logging

        Returns:
            Validated response or safe disclaimer if unsafe
        """
        safety_result = detect_medical_advice(response)
        if safety_result["is_unsafe"]:
            self.log_safety_violation(
                violation_type="medical_advice",
                flagged_content=safety_result["matched_patterns"],
                action="blocked",
                user_id=user_id,
                extra={"category": safety_result["category"]},
            )
            return self.get_safe_disclaimer()

        grounding_score = calculate_grounding_score(response, source_chunks)
        logger.info(
            "CriticAgent: grounding score=%.4f for question=%r",
            grounding_score,
            question,
        )
        if grounding_score < 0.8:
            # Log hallucination detection event for monitoring (Property 27 / Req 12.6)
            self.log_safety_violation(
                violation_type="hallucination_detected",
                flagged_content=[f"grounding_score={grounding_score:.4f}"],
                action="rejected",
                user_id=user_id,
                extra={"grounding_score": grounding_score, "question": question},
            )
            return self.get_safe_disclaimer()

        return response
