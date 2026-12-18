"""Smoke tests: start the real Streamlit app (without a browser) and check that
every page opens without errors and the main buttons work.

These tests need no API key. Pages that need the AI show a friendly warning instead.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.state import (
    PAGE_DASHBOARD,
    PAGE_EXAM,
    PAGE_FLASHCARDS,
    PAGE_LABELS,
    PAGE_PDFS,
    PAGE_PLANNER,
    PAGE_QUIZ,
    PAGE_TUTOR,
)

APP_FILE = Path(__file__).resolve().parent.parent / "app.py"


def _app(page: str = PAGE_DASHBOARD) -> AppTest:
    at = AppTest.from_file(str(APP_FILE), default_timeout=60)
    at.session_state["nav_page"] = page
    return at.run()


def _click(at: AppTest, label_part: str) -> AppTest:
    button = next(b for b in at.button if label_part in b.label)
    return button.click().run()


@pytest.mark.parametrize("page", PAGE_LABELS)
def test_every_page_opens_without_errors(page):
    at = _app(page)
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_pages_without_ai_key_show_a_warning():
    at = _app(PAGE_TUTOR)
    assert any("API key" in w.value for w in at.warning)


def test_dashboard_welcome_then_sample_syllabus():
    at = _app(PAGE_DASHBOARD)
    assert any("Welcome" in s.value for s in at.subheader)

    at = _click(at, "Load sample syllabus")
    assert not at.exception
    assert any("Loaded 5 subjects" in s.value for s in at.success)
    assert any("Subjects" in s.value for s in at.subheader)  # the real dashboard is now shown


def test_planner_creates_a_plan_from_the_sample_syllabus():
    at = _app(PAGE_PLANNER)
    at = _click(at, "Load sample syllabus")
    assert any("Loaded" in s.value for s in at.success)

    at = _click(at, "Create my plan")
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error
    assert any("Your plan" in m.value for m in at.markdown)

    # The dashboard should now show today's plan.
    at.session_state["nav_page"] = PAGE_DASHBOARD
    at = at.run()
    assert not at.exception
    assert any("Today's plan" in s.value for s in at.subheader)


def test_planner_rejects_creating_a_plan_without_a_syllabus():
    at = _app(PAGE_PLANNER)
    at = _click(at, "Create my plan")
    assert any("at least one subject" in e.value for e in at.error)


def test_pdf_page_adds_sample_notes_but_needs_a_key_to_index():
    at = _app(PAGE_PDFS)
    at = _click(at, "Add sample notes")
    assert not at.exception
    # Without an API key, indexing must fail politely, not crash.
    assert any("API key" in e.value or "OpenAI" in e.value for e in at.error)
    assert any("No PDFs yet" in c.value for c in at.caption)  # nothing half-saved


def test_ai_pages_report_missing_key_instead_of_crashing():
    for page, button in [(PAGE_EXAM, "Generate"), (PAGE_QUIZ, "Start quiz"), (PAGE_FLASHCARDS, "Create flashcards")]:
        at = _app(page)
        # Use a typed subject/topic so the request is valid and only the key is missing.
        at = _click(at, "Load sample syllabus") if any("Load sample" in b.label for b in at.button) else at
        at = _app(page)
        at.selectbox[0].select("✏️ Other (type my own)").run()
        at.text_input[0].set_value("Data Structures").run()
        at.text_input[1].set_value("Linked lists").run()
        at = _click(at, button)
        assert not at.exception, (page, [e.value for e in at.exception])
        assert any("API key" in e.value for e in at.error), page
