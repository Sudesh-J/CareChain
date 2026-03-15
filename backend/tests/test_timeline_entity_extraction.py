"""
Property-based and unit tests for TimelineAgent medical entity extraction (Task 7.2)

Validates: Requirements 7.2, 8.2, 8.3, 8.4
"""
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from app.agents.timeline_agent import TimelineAgent

agent = TimelineAgent()

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_KNOWN_TESTS = [
    "CBC", "complete blood count", "MRI", "CT scan", "X-ray",
    "urinalysis", "lipid panel", "HbA1c", "ECG", "ultrasound",
    "liver function test", "TSH", "blood glucose", "biopsy",
    "bone density", "PET scan", "colonoscopy",
]

_KNOWN_MEDS = [
    "metformin", "lisinopril", "atorvastatin", "aspirin", "warfarin",
    "amoxicillin", "prednisone", "insulin", "ibuprofen", "omeprazole",
    "sertraline", "amlodipine", "furosemide", "metoprolol", "losartan",
]

_KNOWN_HOSPITALS = [
    "City General Hospital",
    "St. Mary's Medical Center",
    "Mount Sinai Hospital",
    "Children's Hospital",
    "University Hospital",
    "Regional Medical Center",
    "Memorial Hospital",
    "Community Health Clinic",
]

# ---------------------------------------------------------------------------
# Property 1: Known test names are always detected when present
# Validates: Requirements 7.2, 8.2
# ---------------------------------------------------------------------------

@given(test_name=st.sampled_from(_KNOWN_TESTS))
@settings(max_examples=len(_KNOWN_TESTS))
def test_known_test_names_detected(test_name: str):
    """Any known test name embedded in report text should be extracted."""
    text = f"Patient underwent {test_name} on the scheduled date."
    result = agent.extract_test_names(text)
    result_lower = [r.lower() for r in result]
    assert any(test_name.lower() in r for r in result_lower), (
        f"Expected '{test_name}' in extract_test_names result, got {result}"
    )


# ---------------------------------------------------------------------------
# Property 2: Known medications are always detected when present
# Validates: Requirements 7.2, 8.3
# ---------------------------------------------------------------------------

@given(med=st.sampled_from(_KNOWN_MEDS))
@settings(max_examples=len(_KNOWN_MEDS))
def test_known_medications_detected(med: str):
    """Any known medication name embedded in report text should be extracted."""
    text = f"Patient is currently taking {med} daily as prescribed."
    result = agent.extract_medications(text)
    result_lower = [r.lower() for r in result]
    assert any(med.lower() in r for r in result_lower), (
        f"Expected '{med}' in extract_medications result, got {result}"
    )


# ---------------------------------------------------------------------------
# Property 3: Known hospital names are always detected when present
# Validates: Requirements 7.2, 8.4
# ---------------------------------------------------------------------------

@given(hospital=st.sampled_from(_KNOWN_HOSPITALS))
@settings(max_examples=len(_KNOWN_HOSPITALS))
def test_known_hospitals_detected(hospital: str):
    """Any known hospital name embedded in report text should be extracted."""
    text = f"Patient was admitted to {hospital} for further evaluation."
    result = agent.extract_hospitals(text)
    result_lower = [r.lower() for r in result]
    assert any(hospital.lower() in r for r in result_lower), (
        f"Expected '{hospital}' in extract_hospitals result, got {result}"
    )


# ---------------------------------------------------------------------------
# Property 4: Empty / whitespace text always returns empty lists
# Validates: Requirements 7.2
# ---------------------------------------------------------------------------

@given(text=st.one_of(st.just(""), st.just("   "), st.just("\n\t")))
def test_empty_text_returns_empty_entities(text: str):
    """Empty or whitespace-only text yields empty entity lists."""
    assert agent.extract_test_names(text) == []
    assert agent.extract_medications(text) == []
    assert agent.extract_hospitals(text) == []


# ---------------------------------------------------------------------------
# Property 5: Results contain no duplicates (case-insensitive)
# Validates: Requirements 7.2
# ---------------------------------------------------------------------------

@given(test_name=st.sampled_from(_KNOWN_TESTS), n=st.integers(min_value=2, max_value=4))
@settings(max_examples=50)
def test_test_names_no_duplicates(test_name: str, n: int):
    """Repeating a test name n times yields no duplicate entries."""
    text = " ".join([f"Ordered {test_name}"] * n)
    result = agent.extract_test_names(text)
    lower_results = [r.lower() for r in result]
    # Count how many results contain this test name
    matches = [r for r in lower_results if test_name.lower() in r]
    assert len(matches) <= 1, (
        f"Duplicate entries for '{test_name}': {result}"
    )


@given(med=st.sampled_from(_KNOWN_MEDS), n=st.integers(min_value=2, max_value=4))
@settings(max_examples=50)
def test_medications_no_duplicates(med: str, n: int):
    """Repeating a medication name n times yields no duplicate entries."""
    text = " ".join([f"Taking {med}"] * n)
    result = agent.extract_medications(text)
    lower_results = [r.lower() for r in result]
    matches = [r for r in lower_results if med.lower() in r]
    assert len(matches) <= 1, (
        f"Duplicate entries for '{med}': {result}"
    )


# ---------------------------------------------------------------------------
# Property 6: extract_entities returns all three keys
# Validates: Requirements 7.2
# ---------------------------------------------------------------------------

@given(text=st.text(min_size=0, max_size=200))
@settings(max_examples=100)
def test_extract_entities_always_has_all_keys(text: str):
    """extract_entities always returns a dict with test_names, medications, hospitals."""
    result = agent.extract_entities(text)
    assert "test_names" in result
    assert "medications" in result
    assert "hospitals" in result
    assert isinstance(result["test_names"], list)
    assert isinstance(result["medications"], list)
    assert isinstance(result["hospitals"], list)


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

def test_extract_test_names_empty():
    assert agent.extract_test_names("") == []


def test_extract_medications_empty():
    assert agent.extract_medications("") == []


def test_extract_hospitals_empty():
    assert agent.extract_hospitals("") == []


def test_cbc_detected():
    result = agent.extract_test_names("Ordered CBC and lipid panel.")
    lower = [r.lower() for r in result]
    assert any("cbc" in r for r in lower)
    assert any("lipid panel" in r for r in lower)


def test_mri_detected():
    result = agent.extract_test_names("MRI of the lumbar spine was performed.")
    lower = [r.lower() for r in result]
    assert any("mri" in r for r in lower)


def test_medication_with_dosage():
    result = agent.extract_medications("Prescribed Metformin 500mg twice daily.")
    lower = [r.lower() for r in result]
    assert any("metformin" in r for r in lower)


def test_medication_context_keyword():
    result = agent.extract_medications("Medications: aspirin, lisinopril.")
    lower = [r.lower() for r in result]
    assert any("aspirin" in r for r in lower)


def test_hospital_admitted_to():
    result = agent.extract_hospitals("Patient was admitted to City General Hospital.")
    lower = [r.lower() for r in result]
    assert any("city general hospital" in r for r in lower)


def test_hospital_referred_to():
    result = agent.extract_hospitals("Referred to St. Mary's Medical Center for surgery.")
    lower = [r.lower() for r in result]
    assert any("st. mary" in r for r in lower)


def test_no_false_positives_plain_text():
    """Plain text with no medical entities should return empty lists."""
    text = "The weather was nice today. The patient felt better."
    assert agent.extract_test_names(text) == []
    assert agent.extract_hospitals(text) == []


def test_extract_entities_combined():
    text = (
        "Patient admitted to Memorial Hospital on 2024-03-15. "
        "CBC and lipid panel ordered. "
        "Currently taking metformin 500mg and aspirin 81mg."
    )
    result = agent.extract_entities(text)
    test_lower = [t.lower() for t in result["test_names"]]
    med_lower = [m.lower() for m in result["medications"]]
    hosp_lower = [h.lower() for h in result["hospitals"]]

    assert any("cbc" in t for t in test_lower)
    assert any("lipid panel" in t for t in test_lower)
    assert any("metformin" in m for m in med_lower)
    assert any("aspirin" in m for m in med_lower)
    assert any("memorial hospital" in h for h in hosp_lower)
