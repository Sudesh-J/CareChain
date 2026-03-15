"""
Unit tests for timeline extraction — date parsing, entity extraction,
event categorization, chronological ordering, and manual review flagging.

Covers Requirements 7 and 8, Properties 16-19.
"""
import pytest
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.timeline_agent import TimelineAgent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _agent() -> TimelineAgent:
    return TimelineAgent()


# ===========================================================================
# Date extraction — multiple formats (Req 8, Property 18)
# ===========================================================================

class TestDateExtraction:
    """Verify extract_dates() handles all supported date formats."""

    def test_iso_format(self):
        agent = _agent()
        result = agent.extract_dates("Report date: 2024-01-15")
        assert date(2024, 1, 15) in result

    def test_us_numeric_format(self):
        agent = _agent()
        result = agent.extract_dates("Appointment on 01/15/2024")
        assert date(2024, 1, 15) in result

    def test_european_numeric_format(self):
        agent = _agent()
        result = agent.extract_dates("Date: 15/01/2024")
        assert date(2024, 1, 15) in result

    def test_us_long_form(self):
        agent = _agent()
        result = agent.extract_dates("Seen on January 15, 2024")
        assert date(2024, 1, 15) in result

    def test_european_long_form(self):
        agent = _agent()
        result = agent.extract_dates("Date: 15 January 2024")
        assert date(2024, 1, 15) in result

    def test_multiple_dates_extracted(self):
        agent = _agent()
        text = "Admitted: 2024-01-10. Discharged: 2024-01-15."
        result = agent.extract_dates(text)
        assert date(2024, 1, 10) in result
        assert date(2024, 1, 15) in result

    def test_empty_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_dates("") == []

    def test_none_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_dates(None) == []

    def test_no_dates_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_dates("No dates here at all.") == []

    def test_results_are_sorted_chronologically(self):
        agent = _agent()
        text = "2024-03-01 and 2024-01-01 and 2024-02-01"
        result = agent.extract_dates(text)
        assert result == sorted(result)

    def test_duplicate_dates_deduplicated(self):
        agent = _agent()
        text = "2024-01-15 and again 2024-01-15"
        result = agent.extract_dates(text)
        assert result.count(date(2024, 1, 15)) == 1

    def test_malformed_date_ignored(self):
        agent = _agent()
        result = agent.extract_dates("Date: 99/99/9999 and 2024-01-15")
        assert date(2024, 1, 15) in result


# ===========================================================================
# Medical entity extraction (Req 7, Property 16)
# ===========================================================================

class TestTestNameExtraction:
    """Verify extract_test_names() identifies common lab/diagnostic tests."""

    def test_cbc_extracted(self):
        agent = _agent()
        result = agent.extract_test_names("Patient had a Complete Blood Count done.")
        assert any("blood count" in t.lower() or "cbc" in t.lower() for t in result)

    def test_mri_extracted(self):
        agent = _agent()
        result = agent.extract_test_names("MRI of the brain was ordered.")
        assert any("mri" in t.lower() for t in result)

    def test_ct_scan_extracted(self):
        agent = _agent()
        result = agent.extract_test_names("CT scan of the abdomen performed.")
        assert any("ct" in t.lower() for t in result)

    def test_empty_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_test_names("") == []

    def test_none_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_test_names(None) == []

    def test_no_tests_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_test_names("Patient visited the clinic today.") == []

    def test_deduplication(self):
        agent = _agent()
        result = agent.extract_test_names("CBC ordered. CBC results normal.")
        lower = [t.lower() for t in result]
        cbc_matches = [t for t in lower if "blood count" in t or t == "cbc"]
        assert len(cbc_matches) == 1


class TestMedicationExtraction:
    """Verify extract_medications() identifies drug names."""

    def test_common_drug_extracted(self):
        agent = _agent()
        result = agent.extract_medications("Patient is taking metformin 500mg daily.")
        assert any("metformin" in m.lower() for m in result)

    def test_prescribed_context(self):
        agent = _agent()
        result = agent.extract_medications("Prescribed: lisinopril 10mg")
        assert any("lisinopril" in m.lower() for m in result)

    def test_empty_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_medications("") == []

    def test_none_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_medications(None) == []

    def test_no_medications_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_medications("Blood pressure was 120/80.") == []


class TestHospitalExtraction:
    """Verify extract_hospitals() identifies facility names."""

    def test_hospital_name_extracted(self):
        agent = _agent()
        result = agent.extract_hospitals("Admitted to City General Hospital for observation.")
        assert any("hospital" in h.lower() for h in result)

    def test_medical_center_extracted(self):
        agent = _agent()
        result = agent.extract_hospitals("Referred to St. Mary Medical Center.")
        assert any("medical center" in h.lower() for h in result)

    def test_empty_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_hospitals("") == []

    def test_none_text_returns_empty_list(self):
        agent = _agent()
        assert agent.extract_hospitals(None) == []


# ===========================================================================
# Event type categorization (Req 7, Property 16)
# ===========================================================================

class TestEventCategorization:
    """Verify categorize_event() assigns the correct event type."""

    def test_blood_test_category(self):
        agent = _agent()
        text = "Complete Blood Count results: Hemoglobin 14.2 g/dL, WBC 7500."
        assert agent.categorize_event(text) == "blood_test"

    def test_imaging_category(self):
        agent = _agent()
        text = "MRI brain scan performed. No acute abnormality detected."
        assert agent.categorize_event(text) == "imaging"

    def test_surgery_category(self):
        agent = _agent()
        text = "Patient underwent appendectomy under general anesthesia."
        assert agent.categorize_event(text) == "surgery"

    def test_medication_category(self):
        agent = _agent()
        text = "Prescribed metformin 500mg twice daily for diabetes management."
        assert agent.categorize_event(text) == "medication"

    def test_visit_category(self):
        agent = _agent()
        text = "Patient visited the clinic for a routine checkup. Seen by Dr. Smith."
        assert agent.categorize_event(text) == "visit"

    def test_empty_text_returns_other(self):
        agent = _agent()
        assert agent.categorize_event("") == "other"

    def test_none_text_returns_other(self):
        agent = _agent()
        assert agent.categorize_event(None) == "other"

    def test_unrecognized_text_returns_other(self):
        agent = _agent()
        # Text with no medical keywords — must fall back to "other"
        assert agent.categorize_event("The quick brown fox jumps.") == "other"

    def test_imaging_takes_priority_over_visit(self):
        agent = _agent()
        text = "Patient visited the hospital for an MRI scan of the knee."
        result = agent.categorize_event(text)
        assert result == "imaging"

    def test_ct_scan_is_imaging(self):
        agent = _agent()
        text = "CT scan of the chest was performed to rule out pulmonary embolism."
        assert agent.categorize_event(text) == "imaging"

    def test_x_ray_is_imaging(self):
        agent = _agent()
        text = "Chest X-ray taken. No infiltrates observed."
        assert agent.categorize_event(text) == "imaging"


# ===========================================================================
# extract_entities — combined extraction (Req 7)
# ===========================================================================

class TestExtractEntities:
    """Verify extract_entities() returns all three entity types."""

    def test_returns_required_keys(self):
        agent = _agent()
        result = agent.extract_entities("CBC done at City Hospital. Prescribed aspirin.")
        assert set(result.keys()) == {"test_names", "medications", "hospitals"}

    def test_empty_text_returns_empty_lists(self):
        agent = _agent()
        result = agent.extract_entities("")
        assert result == {"test_names": [], "medications": [], "hospitals": []}

    def test_none_text_returns_empty_lists(self):
        agent = _agent()
        result = agent.extract_entities(None)
        assert result == {"test_names": [], "medications": [], "hospitals": []}


# ===========================================================================
# Chronological ordering (Property 17)
# ===========================================================================

class TestChronologicalOrdering:
    """Verify extracted dates are always returned in chronological order."""

    def test_dates_sorted_ascending(self):
        agent = _agent()
        text = "2024-12-01 and 2024-01-01 and 2024-06-15"
        result = agent.extract_dates(text)
        assert result == sorted(result)

    def test_single_date_is_sorted(self):
        agent = _agent()
        result = agent.extract_dates("2024-05-20")
        assert result == sorted(result)

    def test_mixed_formats_sorted(self):
        agent = _agent()
        text = "March 10, 2024 and 2024-01-05 and 10/15/2024"
        result = agent.extract_dates(text)
        assert result == sorted(result)


# ===========================================================================
# Manual review flagging (Req 8, Property 19)
# ===========================================================================

class TestManualReviewFlagging:
    """
    Verify that reports with no extractable critical data result in empty
    extraction (signalling the caller to flag for manual review).
    """

    def test_no_dates_extracted_from_empty_report(self):
        agent = _agent()
        assert agent.extract_dates("") == []

    def test_no_entities_extracted_from_empty_report(self):
        agent = _agent()
        result = agent.extract_entities("")
        assert result["test_names"] == []
        assert result["medications"] == []
        assert result["hospitals"] == []

    def test_no_dates_from_gibberish(self):
        agent = _agent()
        assert agent.extract_dates("aaaa bbbb cccc dddd") == []

    def test_no_entities_from_gibberish(self):
        agent = _agent()
        result = agent.extract_entities("aaaa bbbb cccc dddd")
        assert result["test_names"] == []
        assert result["medications"] == []
        assert result["hospitals"] == []

    @pytest.mark.anyio
    async def test_extract_timeline_events_returns_empty_without_db(self):
        """extract_timeline_events with no db returns [] — caller must flag."""
        agent = _agent()
        result = await agent.extract_timeline_events("report-1", "user-1", db=None)
        assert result == []

    @pytest.mark.anyio
    async def test_extract_timeline_events_returns_empty_when_report_not_found(self):
        """When the report doesn't exist in DB, returns [] — caller must flag."""
        agent = _agent()
        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db.execute = AsyncMock(return_value=mock_result)

        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_select = MagicMock(return_value=mock_query)
        fake_report_module = MagicMock()
        fake_report_module.Report = MagicMock()

        with patch("sqlalchemy.select", mock_select), \
             patch.dict("sys.modules", {"app.models.report": fake_report_module}):
            result = await agent.extract_timeline_events("report-1", "user-1", db=db)
        assert result == []


# ===========================================================================
# store_timeline_events — persistence and deduplication (Req 7)
# ===========================================================================

class TestStoreTimelineEvents:
    """Verify store_timeline_events() persists events and skips duplicates."""

    def _make_db(self, existing=None):
        """Build an AsyncMock DB session."""
        db = AsyncMock()
        dup_result = MagicMock()
        dup_result.scalar_one_or_none.return_value = existing
        db.execute = AsyncMock(return_value=dup_result)
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        return db

    def _patch_sqlalchemy(self):
        """Patch sqlalchemy.select and the ORM model import to avoid DB engine."""
        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_select = MagicMock(return_value=mock_query)

        fake_te_instance = MagicMock()
        fake_te_class = MagicMock(return_value=fake_te_instance)
        fake_te_module = MagicMock()
        fake_te_module.TimelineEvent = fake_te_class

        return (
            patch("sqlalchemy.select", mock_select),
            patch.dict("sys.modules", {"app.models.timeline_event": fake_te_module}),
            fake_te_instance,
        )

    @pytest.mark.anyio
    async def test_new_event_is_stored(self):
        agent = _agent()
        db = self._make_db(existing=None)
        events = [{
            "user_id": "00000000-0000-0000-0000-000000000001",
            "report_id": "00000000-0000-0000-0000-000000000002",
            "event_date": date(2024, 1, 15),
            "event_type": "blood_test",
            "description": "CBC results",
            "metadata": {},
        }]
        p_select, p_modules, _ = self._patch_sqlalchemy()
        with p_select, p_modules:
            result = await agent.store_timeline_events(events, db)
        assert len(result) == 1
        db.add.assert_called_once()
        db.commit.assert_called_once()

    @pytest.mark.anyio
    async def test_duplicate_event_is_skipped(self):
        agent = _agent()
        existing_event = MagicMock()
        db = self._make_db(existing=existing_event)
        events = [{
            "user_id": "00000000-0000-0000-0000-000000000001",
            "report_id": "00000000-0000-0000-0000-000000000002",
            "event_date": date(2024, 1, 15),
            "event_type": "blood_test",
            "description": "CBC results",
        }]
        p_select, p_modules, _ = self._patch_sqlalchemy()
        with p_select, p_modules:
            result = await agent.store_timeline_events(events, db)
        assert result == []
        db.add.assert_not_called()

    @pytest.mark.anyio
    async def test_empty_events_list_returns_empty(self):
        agent = _agent()
        db = self._make_db()
        p_select, p_modules, _ = self._patch_sqlalchemy()
        with p_select, p_modules:
            result = await agent.store_timeline_events([], db)
        assert result == []
        db.add.assert_not_called()
        db.commit.assert_not_called()
