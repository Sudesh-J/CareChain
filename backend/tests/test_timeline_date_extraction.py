"""
Property-based tests for TimelineAgent date extraction (Task 7.1)

**Validates: Requirements 7.1, 8.1, 8.5**
"""
import pytest
from datetime import date
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from app.agents.timeline_agent import TimelineAgent

agent = TimelineAgent()

# ---------------------------------------------------------------------------
# Helpers / strategies
# ---------------------------------------------------------------------------

# Valid year/month/day ranges for generating real calendar dates
_YEARS = st.integers(min_value=1900, max_value=2099)
_MONTHS = st.integers(min_value=1, max_value=12)


def _days_in_month(year: int, month: int) -> int:
    import calendar
    return calendar.monthrange(year, month)[1]


@st.composite
def valid_dates(draw) -> date:
    year = draw(_YEARS)
    month = draw(_MONTHS)
    day = draw(st.integers(min_value=1, max_value=_days_in_month(year, month)))
    return date(year, month, day)


MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


# ---------------------------------------------------------------------------
# Property 1: ISO format dates are always correctly parsed
# **Validates: Requirements 8.5**
# ---------------------------------------------------------------------------

@given(d=valid_dates())
@settings(max_examples=200)
def test_iso_format_always_parsed(d: date):
    """For any valid date, its ISO representation is always extracted."""
    text = f"Report date: {d.isoformat()} end."
    result = agent.extract_dates(text)
    assert d in result, f"ISO date {d.isoformat()} not found in {result}"


# ---------------------------------------------------------------------------
# Property 2: US long-form dates are always correctly parsed
# **Validates: Requirements 8.5**
# ---------------------------------------------------------------------------

@given(d=valid_dates())
@settings(max_examples=200)
def test_us_long_format_always_parsed(d: date):
    """For any valid date, its US long-form (Month DD, YYYY) is always extracted."""
    month_name = MONTH_NAMES[d.month - 1]
    text = f"Admitted on {month_name} {d.day}, {d.year}."
    result = agent.extract_dates(text)
    assert d in result, f"US long date '{text}' not found in {result}"


# ---------------------------------------------------------------------------
# Property 3: European long-form dates are always correctly parsed
# **Validates: Requirements 8.5**
# ---------------------------------------------------------------------------

@given(d=valid_dates())
@settings(max_examples=200)
def test_european_long_format_always_parsed(d: date):
    """For any valid date, its European long-form (DD Month YYYY) is always extracted."""
    month_name = MONTH_NAMES[d.month - 1]
    text = f"Date of visit: {d.day} {month_name} {d.year}."
    result = agent.extract_dates(text)
    assert d in result, f"EU long date '{text}' not found in {result}"


# ---------------------------------------------------------------------------
# Property 4: Invalid dates (month > 12 or day > 31) are never returned
# **Validates: Requirements 7.1, 8.1**
# ---------------------------------------------------------------------------

@given(
    year=st.integers(min_value=1900, max_value=2099),
    month=st.integers(min_value=13, max_value=99),
    day=st.integers(min_value=1, max_value=31),
)
@settings(max_examples=200)
def test_invalid_month_never_returned(year: int, month: int, day: int):
    """Dates with month > 12 should never appear in results."""
    text = f"Date: {year}-{month:02d}-{day:02d} end."
    result = agent.extract_dates(text)
    for d in result:
        assert 1 <= d.month <= 12, f"Invalid month {d.month} returned"


@given(
    year=st.integers(min_value=1900, max_value=2099),
    month=st.integers(min_value=1, max_value=12),
    day=st.integers(min_value=32, max_value=99),
)
@settings(max_examples=200)
def test_invalid_day_never_returned(year: int, month: int, day: int):
    """Dates with day > 31 should never appear in results."""
    text = f"Date: {year}-{month:02d}-{day:02d} end."
    result = agent.extract_dates(text)
    for d in result:
        assert 1 <= d.day <= 31, f"Invalid day {d.day} returned"


# ---------------------------------------------------------------------------
# Property 5: Returned list is always sorted chronologically
# **Validates: Requirements 7.1**
# ---------------------------------------------------------------------------

@given(dates=st.lists(valid_dates(), min_size=1, max_size=10))
@settings(max_examples=200)
def test_result_always_sorted(dates: list[date]):
    """extract_dates always returns dates in chronological order."""
    # Build text with ISO dates in arbitrary order
    text = " ".join(f"date: {d.isoformat()}" for d in dates)
    result = agent.extract_dates(text)
    assert result == sorted(result), f"Result not sorted: {result}"


# ---------------------------------------------------------------------------
# Property 6: Duplicate dates in text produce only one entry in results
# **Validates: Requirements 7.1**
# ---------------------------------------------------------------------------

@given(d=valid_dates(), n=st.integers(min_value=2, max_value=5))
@settings(max_examples=200)
def test_duplicate_dates_deduplicated(d: date, n: int):
    """Repeating the same ISO date n times yields exactly one entry."""
    text = " ".join([d.isoformat()] * n)
    result = agent.extract_dates(text)
    occurrences = result.count(d)
    assert occurrences == 1, (
        f"Date {d} appeared {occurrences} times in result for text with {n} duplicates"
    )


# ---------------------------------------------------------------------------
# Unit tests for edge cases
# ---------------------------------------------------------------------------

def test_empty_text_returns_empty():
    assert agent.extract_dates("") == []


def test_none_like_empty_text():
    assert agent.extract_dates("   ") == []


def test_no_dates_in_text():
    assert agent.extract_dates("No dates here at all.") == []


def test_iso_date_extracted():
    result = agent.extract_dates("Report from 2024-01-15.")
    assert date(2024, 1, 15) in result


def test_us_numeric_date_extracted():
    # 01/15/2024 — unambiguous as US (day=15 > 12)
    result = agent.extract_dates("Visit on 01/15/2024.")
    assert date(2024, 1, 15) in result


def test_european_numeric_date_extracted():
    # 15/01/2024 — unambiguous as EU (first part 15 > 12)
    result = agent.extract_dates("Visit on 15/01/2024.")
    assert date(2024, 1, 15) in result


def test_us_long_date_extracted():
    result = agent.extract_dates("Admitted January 15, 2024.")
    assert date(2024, 1, 15) in result


def test_european_long_date_extracted():
    result = agent.extract_dates("Date: 15 January 2024.")
    assert date(2024, 1, 15) in result


def test_multiple_formats_in_one_text():
    text = "ISO: 2024-03-10. US: March 10, 2024. EU: 10 March 2024."
    result = agent.extract_dates(text)
    assert date(2024, 3, 10) in result
    assert len(result) >= 1


def test_sorted_multiple_dates():
    text = "2024-06-01 and 2023-01-15 and 2024-01-01"
    result = agent.extract_dates(text)
    assert result == sorted(result)
    assert result[0] == date(2023, 1, 15)
