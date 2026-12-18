from datetime import date, timedelta

import pytest

from services.errors import InputValidationError
from services.validation import (
    validate_count,
    validate_exam_date,
    validate_hours,
    validate_pdf,
    validate_text,
)


def test_validate_text_strips_spaces():
    assert validate_text("  pointers  ", "topic") == "pointers"


@pytest.mark.parametrize("bad", ["", "   ", None, "a"])
def test_validate_text_rejects_empty_or_too_short(bad):
    with pytest.raises(InputValidationError):
        validate_text(bad, "topic")


def test_validate_text_rejects_too_long():
    with pytest.raises(InputValidationError):
        validate_text("x" * 50, "topic", max_len=10)


def test_validate_count_range():
    assert validate_count(5, "Number", low=1, high=10) == 5
    with pytest.raises(InputValidationError):
        validate_count(0, "Number", low=1, high=10)
    with pytest.raises(InputValidationError):
        validate_count("abc", "Number", low=1, high=10)


@pytest.mark.parametrize("hours", [0.5, 3, 16])
def test_validate_hours_accepts_sensible_values(hours):
    assert validate_hours(hours) == float(hours)


@pytest.mark.parametrize("hours", [0, 0.2, 17, "many"])
def test_validate_hours_rejects_bad_values(hours):
    with pytest.raises(InputValidationError):
        validate_hours(hours)


def test_exam_date_rules():
    today = date(2026, 12, 18)
    assert validate_exam_date(None, today=today) is None
    assert validate_exam_date(today, today=today) == today
    with pytest.raises(InputValidationError):
        validate_exam_date(today - timedelta(days=1), today=today)


def test_validate_pdf_checks():
    good = b"%PDF-1.7\n..."
    validate_pdf("notes.pdf", good, max_mb=1)  # no error
    with pytest.raises(InputValidationError):
        validate_pdf("notes.txt", good, max_mb=1)
    with pytest.raises(InputValidationError):
        validate_pdf("notes.pdf", b"", max_mb=1)
    with pytest.raises(InputValidationError):
        validate_pdf("notes.pdf", b"not a pdf at all", max_mb=1)
    with pytest.raises(InputValidationError):
        validate_pdf("notes.pdf", good + b"0" * (2 * 1024 * 1024), max_mb=1)
