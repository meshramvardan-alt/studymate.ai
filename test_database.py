from datetime import date

import pytest

from database.db import Database
from services.errors import InputValidationError


@pytest.fixture()
def db(tmp_path):
    return Database(tmp_path / "test.db")


def test_subjects_and_duplicates(db):
    sid = db.add_subject("Programming in C", date(2027, 1, 20))
    assert db.get_subject_by_name("programming in c")["id"] == sid  # case-insensitive
    with pytest.raises(InputValidationError):
        db.add_subject("PROGRAMMING IN C")
    with pytest.raises(InputValidationError):
        db.add_subject("   ")


def test_topics_status_and_touch(db):
    sid = db.add_subject("Maths")
    tid = db.add_topic(sid, "Matrices")
    assert db.add_topic(sid, "matrices") == tid  # duplicate returns the same topic
    assert db.list_topics(sid)[0]["status"] == "not_started"

    db.touch_topic("Maths", "Matrices")
    assert db.list_topics(sid)[0]["status"] == "in_progress"

    db.set_topic_status(tid, "completed")
    db.touch_topic("Maths", "Matrices")  # must not downgrade a completed topic
    assert db.list_topics(sid)[0]["status"] == "completed"

    with pytest.raises(InputValidationError):
        db.set_topic_status(tid, "finished-ish")


def test_deleting_subject_removes_its_topics(db):
    sid = db.add_subject("Physics")
    db.add_topic(sid, "Laser")
    db.delete_subject(sid)
    assert db.list_topics() == []


def test_quiz_results_and_topic_accuracy(db):
    db.record_quiz(
        "C",
        None,
        [
            {"topic": "Loops", "question": "q1", "correct": True},
            {"topic": "Loops", "question": "q2", "correct": False},
            {"topic": "Pointers", "question": "q3", "correct": False},
        ],
    )
    attempts = db.list_quiz_attempts()
    assert attempts[0]["score"] == 1 and attempts[0]["num_questions"] == 3

    accuracy = {r["topic"]: r for r in db.topic_accuracy()}
    assert accuracy["Loops"]["accuracy"] == 50.0
    assert accuracy["Pointers"]["accuracy"] == 0.0
    assert db.topic_accuracy()[0]["topic"] == "Pointers"  # weakest first

    with pytest.raises(InputValidationError):
        db.record_quiz("C", None, [])


def test_flashcards_lifecycle(db):
    added = db.add_flashcards(
        [{"question": "What is a pointer?", "answer": "An address holder"}, {"question": "", "answer": "skipped"}],
        subject="C",
        topic="Pointers",
        source="AI",
    )
    assert added == 1
    assert db.flashcard_stats() == {"total": 1, "due": 1}

    card_id = db.list_flashcards()[0]["id"]
    db.record_flashcard_review(card_id, knew_it=True)
    assert db.flashcard_stats()["due"] == 0
    db.record_flashcard_review(card_id, knew_it=False)
    assert db.flashcard_stats()["due"] == 1
    assert db.list_flashcards(only_due=True)[0]["times_reviewed"] == 2

    db.delete_flashcard(card_id)
    assert db.list_flashcards() == []


def test_documents(db):
    doc_id = db.add_document("notes.pdf", "abc123", pages=4, chunks=0)
    db.set_document_chunks(doc_id, 9)
    assert db.get_document_by_hash("abc123")["chunks"] == 9
    assert db.get_document_by_hash("zzz") is None
    db.delete_document(doc_id)
    assert db.list_documents() == []


def test_plan_round_trip(db):
    assert db.latest_plan() is None
    plan = [{"date": "2026-12-19", "items": [{"subject": "C", "topic": "Loops", "hours": 1.0, "kind": "learn"}]}]
    db.save_plan(3.0, plan)
    saved = db.latest_plan()
    assert saved["hours_per_day"] == 3.0
    assert saved["plan"] == plan
