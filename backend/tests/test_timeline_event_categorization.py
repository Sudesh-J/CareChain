"""
Property-based and unit tests for TimelineAgent event categorization (Task 7.3)

**Validates: Requirements 7.3**
"""
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.agents.timeline_agent import TimelineAgent

agent = TimelineAgent()

VALID_TYPES = {"blood_test", "imaging", "surgery", "medication", "visit", "other"}

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_IMAGING_TEXTS = [
    "MRI of the lumbar spine was performed.",
    "CT scan of the chest revealed no abnormalities.",
    "Chest X-ray taken on admission.",
    "Ultrasound of the abdomen ordered.",
    "PET scan scheduled for next week.",
    "Mammography screening completed.",
    "Colonoscopy performed under sedation.",
    "Echocardiography showed normal function.",
]

_BLOOD_TEST_TEXTS = [
    "CBC and lipid panel ordered.",
    "Complete blood count results reviewed.",
    "HbA1c level measured at 6.5%.",
    "Liver function test (LFT) results normal.",
    "TSH and T4 thyroid panel ordered.",
    "Urinalysis showed no infection.",
    "Blood glucose fasting test performed.",
    "ECG showed normal sinus rhythm.",
]

_SURGERY_TEXTS = [
    "Patient underwent appendectomy under general anesthesia.",
    "Laparoscopic cholecystectomy performed successfully.",
    "Post-operative care instructions provided.",
    "Surgical wound closure with sutures.",
    "Bypass surgery scheduled for next month.",
    "Preoperative assessment completed.",
]

_MEDICATION_TEXTS = [
    "Prescribed metformin 500mg twice daily.",
    "Medications: aspirin 81mg, lisinopril 10mg.",
    "Patient started on warfarin 5mg.",
    "Dosage of atorvastatin increased to 40mg.",
    "Prescription refill for omeprazole.",
]

_VISIT_TEXTS = [
    "Patient admitted to City General Hospital.",
    "Follow-up appointment scheduled.",
    "Outpatient consultation with cardiologist.",
    "Discharged from hospital after 3 days.",
    "Referred to specialist clinic.",
    "Emergency room visit for chest pain.",
]


# ---------------------------------------------------------------------------
# Property 1: categorize_event always returns a valid event type
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.text(min_size=0, max_size=500))
@settings(max_examples=200)
def test_categorize_always_returns_valid_type(text: str):
    """categorize_event always returns one of the six valid event types."""
    result = agent.categorize_event(text)
    assert result in VALID_TYPES, f"Invalid event type '{result}' for text: {text!r}"


# ---------------------------------------------------------------------------
# Property 2: Imaging texts are categorized as imaging
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.sampled_from(_IMAGING_TEXTS))
@settings(max_examples=len(_IMAGING_TEXTS))
def test_imaging_texts_categorized_correctly(text: str):
    """Known imaging report texts should be categorized as 'imaging'."""
    result = agent.categorize_event(text)
    assert result == "imaging", f"Expected 'imaging' for: {text!r}, got '{result}'"


# ---------------------------------------------------------------------------
# Property 3: Blood test texts are categorized as blood_test
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.sampled_from(_BLOOD_TEST_TEXTS))
@settings(max_examples=len(_BLOOD_TEST_TEXTS))
def test_blood_test_texts_categorized_correctly(text: str):
    """Known blood test report texts should be categorized as 'blood_test'."""
    result = agent.categorize_event(text)
    assert result == "blood_test", f"Expected 'blood_test' for: {text!r}, got '{result}'"


# ---------------------------------------------------------------------------
# Property 4: Surgery texts are categorized as surgery
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.sampled_from(_SURGERY_TEXTS))
@settings(max_examples=len(_SURGERY_TEXTS))
def test_surgery_texts_categorized_correctly(text: str):
    """Known surgery report texts should be categorized as 'surgery'."""
    result = agent.categorize_event(text)
    assert result == "surgery", f"Expected 'surgery' for: {text!r}, got '{result}'"


# ---------------------------------------------------------------------------
# Property 5: Medication texts are categorized as medication
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.sampled_from(_MEDICATION_TEXTS))
@settings(max_examples=len(_MEDICATION_TEXTS))
def test_medication_texts_categorized_correctly(text: str):
    """Known medication report texts should be categorized as 'medication'."""
    result = agent.categorize_event(text)
    assert result == "medication", f"Expected 'medication' for: {text!r}, got '{result}'"


# ---------------------------------------------------------------------------
# Property 6: Visit texts are categorized as visit
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(text=st.sampled_from(_VISIT_TEXTS))
@settings(max_examples=len(_VISIT_TEXTS))
def test_visit_texts_categorized_correctly(text: str):
    """Known visit report texts should be categorized as 'visit'."""
    result = agent.categorize_event(text)
    assert result == "visit", f"Expected 'visit' for: {text!r}, got '{result}'"


# ---------------------------------------------------------------------------
# Property 7: Pre-extracted entities are respected
# **Validates: Requirements 7.3**
# ---------------------------------------------------------------------------

@given(med=st.sampled_from(["metformin", "aspirin", "lisinopril", "warfarin"]))
@settings(max_examples=20)
def test_categorize_uses_provided_entities(med: str):
    """When entities with medications are provided, result should be 'medication'."""
    entities = {"test_names": [], "medications": [med], "hospitals": []}
    result = agent.categorize_event(f"Patient is taking {med}.", entities=entities)
    assert result == "medication", (
        f"Expected 'medication' with entities={entities}, got '{result}'"
    )


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

def test_empty_text_returns_other():
    assert agent.categorize_event("") == "other"


def test_whitespace_text_returns_other():
    assert agent.categorize_event("   ") == "other"


def test_unrelated_text_returns_other():
    result = agent.categorize_event("The weather was nice today.")
    assert result == "other"


def test_mri_categorized_as_imaging():
    assert agent.categorize_event("MRI of the brain performed.") == "imaging"


def test_ct_scan_categorized_as_imaging():
    assert agent.categorize_event("CT scan of the abdomen ordered.") == "imaging"


def test_xray_categorized_as_imaging():
    assert agent.categorize_event("Chest X-ray taken.") == "imaging"


def test_cbc_categorized_as_blood_test():
    assert agent.categorize_event("CBC ordered for routine check.") == "blood_test"


def test_lipid_panel_categorized_as_blood_test():
    assert agent.categorize_event("Lipid panel results reviewed.") == "blood_test"


def test_surgery_categorized_correctly():
    assert agent.categorize_event("Patient underwent surgery under anesthesia.") == "surgery"


def test_prescription_categorized_as_medication():
    assert agent.categorize_event("Prescribed metformin 500mg daily.") == "medication"


def test_hospital_visit_categorized_as_visit():
    assert agent.categorize_event("Patient admitted to Memorial Hospital.") == "visit"


def test_follow_up_categorized_as_visit():
    assert agent.categorize_event("Follow-up appointment with cardiologist.") == "visit"


def test_categorize_with_entities_imaging():
    entities = {
        "test_names": ["MRI", "CT scan"],
        "medications": [],
        "hospitals": [],
    }
    result = agent.categorize_event("Imaging studies performed.", entities=entities)
    assert result == "imaging"


def test_categorize_with_entities_blood_test():
    entities = {
        "test_names": ["CBC", "lipid panel"],
        "medications": [],
        "hospitals": [],
    }
    result = agent.categorize_event("Lab results reviewed.", entities=entities)
    assert result == "blood_test"


def test_categorize_with_entities_visit():
    entities = {
        "test_names": [],
        "medications": [],
        "hospitals": ["City General Hospital"],
    }
    result = agent.categorize_event("Patient seen at hospital.", entities=entities)
    assert result == "visit"


def test_categorize_returns_string():
    result = agent.categorize_event("Some medical text.")
    assert isinstance(result, str)
