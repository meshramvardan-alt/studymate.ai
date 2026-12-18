"""End-to-end UI tests with a FAKE AI.

The real Streamlit app runs, but the OpenAI parts are swapped for the stand-ins
in tests/helpers.py. This proves the buttons, forms and database all work together,
without spending money or needing internet.
"""

import pytest
from streamlit.testing.v1 import AppTest

from tests.helpers import FakeLLM, HashEmbeddings
from tests.test_app_smoke import APP_FILE, _click
from ui import state
from ui.state import PAGE_DASHBOARD, PAGE_EXAM, PAGE_FLASHCARDS, PAGE_PDFS, PAGE_QUIZ, PAGE_TUTOR

OTHER = "✏️ Other (type my own)"


def _question(i, correct=0, topic="Linked lists"):
    return {
        "question": f"Question {i}?",
        "options": [f"right {i}", f"wrong a{i}", f"wrong b{i}", f"wrong c{i}"],
        "correct_index": correct,
        "explanation": f"Because {i}.",
        "topic": topic,
    }


@pytest.fixture()
def fake_ai(monkeypatch):
    llm = FakeLLM(
        text=lambda system, user: "A pointer stores an address [1]." if "Study material" in user else "Tutor reply",
        json_data={
            "questions": [_question(1), _question(2)],
            "cards": [{"question": "What is a node?", "answer": "A data item plus a link."},
                      {"question": "What is NULL?", "answer": "A pointer to nothing."}],
        },
    )
    monkeypatch.setattr(state, "LLMService", lambda *args, **kwargs: llm)
    monkeypatch.setattr(state, "OpenAIEmbeddings", lambda **kwargs: HashEmbeddings())
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-key")
    return llm


def _open(page):
    at = AppTest.from_file(str(APP_FILE), default_timeout=60)
    at.session_state["nav_page"] = page
    return at.run()


def _fill_custom_topic(at, subject="Data Structures", topic="Linked lists"):
    at.selectbox[0].select(OTHER).run()
    at.text_input[0].set_value(subject).run()
    at.text_input[1].set_value(topic).run()
    return at


def test_tutor_answers_a_question(fake_ai):
    at = _open(PAGE_TUTOR)
    assert not at.warning  # key is configured, so no warning banner
    at.chat_input[0].set_value("Explain pointers").run()
    assert not at.exception
    assert any("Tutor reply" in m.value for m in at.chat_message[-1].markdown)


def test_pdf_upload_then_ask_with_sources_and_delete(fake_ai):
    at = _open(PAGE_PDFS)
    at = _click(at, "Add sample notes")
    assert not at.exception
    assert any("4 pages" in s.value for s in at.success)
    assert any("Your library (1)" in s.value for s in at.subheader)

    at.text_area[0].set_value("What is a pointer?").run()
    at = _click(at, "Get answer")
    assert not at.exception, [e.value for e in at.exception]
    assert any("pointer stores an address" in m.value for m in at.markdown)
    assert any("Sources" in e.label for e in at.expander)

    at = _click(at, "Remove")
    assert any("No PDFs yet" in c.value for c in at.caption)


def test_uploading_the_same_pdf_twice_is_refused(fake_ai):
    at = _open(PAGE_PDFS)
    at = _click(at, "Add sample notes")
    at = _click(at, "Add sample notes")
    assert any("already uploaded" in e.value for e in at.error)


def test_quiz_full_flow_scores_and_flags_weak_topic(fake_ai):
    at = _fill_custom_topic(_open(PAGE_QUIZ))
    at = _click(at, "Start quiz")
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.radio) >= 2

    # Answer by option TEXT, because the app shuffles the options. Get the first one right, the second wrong.
    def pick(radio, want_right):
        for index in range(4):
            label = radio.options[index]
            is_right = "right" in label
            if is_right == want_right:
                radio.set_value(index)
                return

    quiz_radios = [r for r in at.radio if r.label.startswith("Answer for question")]
    pick(quiz_radios[0], True)
    pick(quiz_radios[1], False)
    # No at.run() here: values inside a form are only committed by the submit click itself.
    at = _click(at, "Submit answers")
    assert not at.exception, [e.value for e in at.exception]
    shown = [s.value for s in at.subheader]
    assert any("scored 1/2" in value for value in shown), shown

    # Dashboard now knows about the quiz.
    at.session_state["nav_page"] = PAGE_DASHBOARD
    at = at.run()
    assert not at.exception
    shown = [s.value for s in at.subheader]
    assert any("Recent quizzes" in value for value in shown), shown


def test_exam_page_generates_and_offers_download(fake_ai):
    at = _fill_custom_topic(_open(PAGE_EXAM))
    at = _click(at, "Generate")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Tutor reply" in m.value for m in at.markdown)
    assert fake_ai.calls and "Linked lists" in fake_ai.calls[-1]["user"]


def test_flashcards_create_then_study(fake_ai):
    at = _fill_custom_topic(_open(PAGE_FLASHCARDS))
    at = _click(at, "Create flashcards")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Saved 2 new flashcards" in s.value for s in at.success)

    at = _click(at, "Start studying")
    assert any("What is a node?" in m.value or "What is NULL?" in m.value for m in at.markdown)
    at = _click(at, "Show answer")
    at = _click(at, "I knew it")
    at = _click(at, "Show answer")
    at = _click(at, "Need more practice")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Session complete" in s.value for s in at.success)
