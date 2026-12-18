"""Input validation helpers.

Every value that comes from the user (text boxes, uploads, sliders) passes
through one of these functions before the rest of the app touches it.
"""

from __future__ import annotations

from datetime import date

from services.errors import InputValidationError

PDF_MAGIC = b"%PDF"


def validate_text(value: str | None, field: str, *, min_len: int = 2, max_len: int = 2000) -> str:
    """Return the cleaned text or raise a friendly error."""
    cleaned = (value or "").strip()
    if len(cleaned) < min_len:
        raise InputValidationError(
            f"Please enter your {field} (at least {min_len} characters)."
        )
    if len(cleaned) > max_len:
        raise InputValidationError(
            f"Your {field} is too long ({len(cleaned)} characters). "
            f"Please keep it under {max_len} characters."
        )
    return cleaned


def validate_count(value: int, field: str, *, low: int, high: int) -> int:
    """Check that a number is inside an allowed range."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise InputValidationError(f"{field} must be a whole number.") from None
    if not low <= number <= high:
        raise InputValidationError(f"{field} must be between {low} and {high}.")
    return number


def validate_hours(value: float) -> float:
    """Study hours per day must be sensible (0.5 to 16)."""
    try:
        hours = float(value)
    except (TypeError, ValueError):
        raise InputValidationError("Study hours per day must be a number.") from None
    if not 0.5 <= hours <= 16:
        raise InputValidationError("Study hours per day must be between 0.5 and 16.")
    return hours


def validate_exam_date(value: date | None, *, today: date | None = None) -> date | None:
    """An exam date is optional, but if given it must not be in the past."""
    if value is None:
        return None
    today = today or date.today()
    if value < today:
        raise InputValidationError("The exam date is in the past. Please pick today or a later date.")
    return value


def validate_pdf(file_name: str, data: bytes, *, max_mb: int) -> None:
    """Basic checks before we even try to open a PDF."""
    if not file_name.lower().endswith(".pdf"):
        raise InputValidationError(f"'{file_name}' is not a PDF file.")
    if not data:
        raise InputValidationError(f"'{file_name}' is empty (0 bytes).")
    if len(data) > max_mb * 1024 * 1024:
        raise InputValidationError(
            f"'{file_name}' is larger than {max_mb} MB. Please upload a smaller file "
            "or split it into parts."
        )
    if not data.lstrip()[:4] == PDF_MAGIC:
        raise InputValidationError(
            f"'{file_name}' does not look like a real PDF (it may be damaged or renamed)."
        )
