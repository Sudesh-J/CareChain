"""
File type validation for medical report uploads.

Validates files using both MIME type / extension AND magic-byte (file signature)
inspection to prevent content-type spoofing.

Supported formats (Requirement 4, AC 4.1):
  - PDF   (.pdf,  application/pdf)
  - JPEG  (.jpg / .jpeg, image/jpeg)
  - PNG   (.png,  image/png)
  - DICOM (.dcm,  application/dicom)
"""

from dataclasses import dataclass
from typing import Optional


# ---------------------------------------------------------------------------
# Allowed types registry
# ---------------------------------------------------------------------------

ALLOWED_MIME_TYPES: frozenset[str] = frozenset({
    "application/pdf",
    "image/jpeg",
    "image/png",
    "application/dicom",
})

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".dcm",
})

# Magic-byte signatures: (offset, bytes_to_match)
# Each entry is (offset_in_file, expected_bytes_prefix)
_MAGIC_SIGNATURES: list[tuple[int, bytes]] = [
    (0, b"%PDF"),                          # PDF
    (0, b"\xff\xd8\xff"),                  # JPEG
    (0, b"\x89PNG\r\n\x1a\n"),            # PNG
    (128, b"DICM"),                        # DICOM (preamble at byte 128)
]


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    valid: bool
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_file_type(
    file_content: bytes,
    filename: str,
    content_type: str,
) -> ValidationResult:
    """
    Validate that *file_content* is an accepted medical file format.

    Checks (in order):
    1. MIME type or file extension must be in the allowed set.
    2. File magic bytes must match the declared/detected format.

    Returns a :class:`ValidationResult` with ``valid=True`` on success,
    or ``valid=False`` and a human-readable ``error`` message on failure.

    Satisfies: Requirement 4 AC 4.1 (accept PDF/JPG/PNG/DICOM) and
               AC 4.6 (reject unsupported formats with an error).
    """
    mime = (content_type or "").strip().lower()
    ext = _extract_extension(filename)

    # --- Step 1: MIME type / extension allow-list ---
    mime_ok = mime in ALLOWED_MIME_TYPES
    ext_ok = ext in ALLOWED_EXTENSIONS

    if not mime_ok and not ext_ok:
        label = mime or ext or "unknown"
        return ValidationResult(
            valid=False,
            error=(
                f"Unsupported file format '{label}'. "
                "Allowed formats: PDF, JPG, PNG, DICOM."
            ),
        )

    # --- Step 2: Magic-byte verification ---
    if not _magic_bytes_match(file_content):
        return ValidationResult(
            valid=False,
            error=(
                "File content does not match a recognised medical format. "
                "Allowed formats: PDF, JPG, PNG, DICOM."
            ),
        )

    return ValidationResult(valid=True)


def validate_file_size(file_content: bytes, max_size_bytes: int) -> ValidationResult:
    """
    Validate that *file_content* does not exceed *max_size_bytes*.

    Returns a :class:`ValidationResult` with ``valid=True`` if the file is
    within the limit, or ``valid=False`` with a human-readable ``error``
    message if it is oversized.

    Satisfies: Requirement 4 AC 4.2 (validate file size before processing) and
               AC 4.7 (reject oversized files with a size error).
    """
    file_size = len(file_content)
    if file_size <= max_size_bytes:
        return ValidationResult(valid=True)

    file_size_mb = file_size / (1024 * 1024)
    max_size_mb = max_size_bytes / (1024 * 1024)
    return ValidationResult(
        valid=False,
        error=(
            f"File size {file_size_mb:.2f} MB exceeds the maximum allowed size of "
            f"{max_size_mb:.0f} MB."
        ),
    )


def is_allowed_extension(filename: str) -> bool:
    """Return True if *filename* has an allowed extension."""
    return _extract_extension(filename) in ALLOWED_EXTENSIONS


def is_allowed_mime_type(mime_type: str) -> bool:
    """Return True if *mime_type* is in the allowed set."""
    return (mime_type or "").strip().lower() in ALLOWED_MIME_TYPES


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_extension(filename: str) -> str:
    """Return the lower-cased file extension including the dot, or ''."""
    filename = (filename or "").strip()
    if "." not in filename:
        return ""
    return "." + filename.rsplit(".", 1)[-1].lower()


def _magic_bytes_match(content: bytes) -> bool:
    """Return True if *content* starts with any known magic-byte signature."""
    for offset, signature in _MAGIC_SIGNATURES:
        end = offset + len(signature)
        if len(content) >= end and content[offset:end] == signature:
            return True
    return False
