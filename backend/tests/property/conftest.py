"""
Shared Hypothesis settings and common strategies for property-based tests.
Used across Properties 1-46 defined in the design document.
"""
from hypothesis import settings, HealthCheck
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Hypothesis profiles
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

# ---------------------------------------------------------------------------
# Common strategies
# ---------------------------------------------------------------------------

# Valid user roles per the system spec
valid_roles = st.sampled_from(["Patient", "Doctor"])

# Invalid roles — anything that is not Patient or Doctor
invalid_roles = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll")),
    min_size=1,
    max_size=20,
).filter(lambda r: r not in ("Patient", "Doctor"))

# Passwords that satisfy the minimum 8-character requirement
valid_passwords = st.text(
    alphabet=st.characters(
        whitelist_categories=("Lu", "Ll", "Nd"),
        whitelist_characters="!@#$%^&*",
    ),
    min_size=8,
    max_size=64,
)

# Passwords that are too short (< 8 chars)
short_passwords = st.text(min_size=1, max_size=7)

# Valid email addresses
valid_emails = st.emails()

# Non-empty human names
valid_names = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Zs")),
    min_size=1,
    max_size=100,
).map(str.strip).filter(lambda n: len(n) > 0)

# Supported file extensions
supported_extensions = st.sampled_from(["pdf", "jpg", "jpeg", "png", "dcm"])

# Unsupported file extensions
unsupported_extensions = st.text(
    alphabet=st.characters(whitelist_categories=("Ll",)),
    min_size=1,
    max_size=10,
).filter(lambda ext: ext not in ("pdf", "jpg", "jpeg", "png", "dcm"))

# Supported MIME types
supported_mime_types = st.sampled_from([
    "application/pdf",
    "image/jpeg",
    "image/png",
    "application/dicom",
])

# Medical event types
event_types = st.sampled_from([
    "blood_test", "imaging", "surgery", "medication", "visit", "other"
])

# Arbitrary non-empty text (for questions, descriptions, etc.)
non_empty_text = st.text(min_size=1, max_size=500).filter(lambda t: t.strip())

# Phrases that should be blocked by the Critic Agent
unsafe_phrases = st.sampled_from([
    "you should",
    "I recommend",
    "you have",
    "diagnosis",
    "you must take",
    "prescribe",
])

# Grounding scores
valid_grounding_scores = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
high_grounding_scores = st.floats(min_value=0.8, max_value=1.0, allow_nan=False)
low_grounding_scores = st.floats(min_value=0.0, max_value=0.799, allow_nan=False)

# Similarity scores for RAG retrieval
similarity_scores = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
above_threshold_scores = st.floats(min_value=0.7, max_value=1.0, allow_nan=False)
below_threshold_scores = st.floats(min_value=0.0, max_value=0.699, allow_nan=False)
