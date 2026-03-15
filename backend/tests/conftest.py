import pytest
from hypothesis import settings, HealthCheck

# ---------------------------------------------------------------------------
# Hypothesis profiles (available to all tests in the backend/tests tree)
# ---------------------------------------------------------------------------

settings.register_profile(
    "ci",
    max_examples=100,
    suppress_health_check=[HealthCheck.too_slow],
    deadline=None,
)

settings.register_profile(
    "dev",
    max_examples=10,
    suppress_health_check=[HealthCheck.too_slow],
    deadline=None,
)

settings.register_profile(
    "default",
    max_examples=50,
    suppress_health_check=[HealthCheck.too_slow],
    deadline=None,
)

settings.load_profile("default")


@pytest.fixture
def anyio_backend():
    return "asyncio"
