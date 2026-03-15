"""
Smoke-test to verify the Hypothesis property-based testing framework is
correctly installed and configured.
"""
from hypothesis import given, settings
from hypothesis import strategies as st


@given(s=st.text())
@settings(max_examples=50)
def test_string_reversed_twice_is_original(s: str) -> None:
    """
    Property: reversing a string twice always yields the original string.
    This is a simple sanity check that Hypothesis is working correctly.
    """
    assert s[::-1][::-1] == s


@given(a=st.integers(), b=st.integers())
@settings(max_examples=50)
def test_addition_is_commutative(a: int, b: int) -> None:
    """
    Property: integer addition is commutative (a + b == b + a).
    Another basic smoke-test for the framework setup.
    """
    assert a + b == b + a


@given(lst=st.lists(st.integers()))
@settings(max_examples=50)
def test_list_length_preserved_after_sort(lst: list) -> None:
    """
    Property: sorting a list does not change its length.
    Verifies that Hypothesis list strategies work correctly.
    """
    assert len(sorted(lst)) == len(lst)
