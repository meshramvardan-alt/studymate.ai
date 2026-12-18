import sqlite3
from datetime import date, datetime, timedelta

import pytest

from config import SAMPLE_SYLLABUS_PATH
from database.db import Database
from services.progress_service import ProgressService
from services.syllabus_service import load_sample_syllabus, parse_topic_lines


@pytest.fixture()
def db(tmp_path):
    return Database(tmp_path / "progress.db")


def test_sample_syllabus_loads_once(db):
    today = date(2026, 12, 18)
    first = load_sample_syllabus(db, SAMPLE_SYLLABUS_PATH, today=today)
    assert first["subjects"] == 5 and first["topics"] > 30 and first["skipped"] == 0
    c = db.get_subject_by_name("Programming in C")
    assert c["exam_date"] == (today + timedelta(days=28)).isoformat()

    again = load_sample_syllabus(db, SAMPLE_SYLLABUS_PATH, today=today)
    assert again == {"subjects": 0, "topics": 0, "skipped": 5}


def test_parse_topic_lines_cleans_bullets_numbers_and_duplicates():
    text = "1. Arrays\n- Linked Lists\n* Stacks\n\n  Queues  \nstacks\n2) Trees\n3D graphics\n."
    assert parse_topic_lines(text) == ["Arrays", "Linked Lists", "Stacks", "Queues", "2) Trees", "3D graphics"]


def test_summary_counts(db):
    sid = db.add_subject("C")
    done = db.add_topic(sid, "Loops")
    db.add_topic(sid, "Pointers")
    db.set_topic_status(done, "completed")
    db.record_quiz("C", None, [{"topic": "Loops", "question": "q", "correct": True},
                               {"topic": "Loops", "question": "q2", "correct": False}])
    db.add_flashcards([{"question": "Q", "answer": "A"}])

    summary = ProgressService(db).summary()
    assert summary["subjects"] == 1
    assert (summary["topics_total"], summary["topics_completed"], summary["completion_percent"]) == (2, 1, 50)
    assert summary["average_quiz_percent"] == 50
    assert summary["flashcards_due"] == 1


def test_summary_is_safe_when_empty(db):
    summary = ProgressService(db).summary()
    assert summary["completion_percent"] == 0 and summary["average_quiz_percent"] is None


def test_subject_progress_sorted_by_nearest_exam(db):
    today = date(2026, 12, 18)
    far = db.add_subject("Far", today + timedelta(days=40))
    near = db.add_subject("Near", today + timedelta(days=3))
    db.add_subject("NoDate")
    db.add_topic(far, "x")
    rows = ProgressService(db).subject_progress(today=today)
    assert [r["subject"] for r in rows] == ["Near", "Far", "NoDate"]
    assert rows[0]["days_left"] == 3 and rows[2]["days_left"] is None


def test_weak_topics_and_revision(db):
    progress = ProgressService(db)
    db.record_quiz(
        "C",
        None,
        [
            {"topic": "Pointers", "question": "q1", "correct": False},
            {"topic": "Pointers", "question": "q2", "correct": False},
            {"topic": "Loops", "question": "q3", "correct": True},
        ],
    )
    weak = progress.weak_topics()
    assert [w["topic"] for w in weak] == ["Pointers"]
    assert progress.weak_topics(min_answers=3) == []

    revision = progress.revision_needed()
    assert revision[0]["topic"] == "Pointers" and "0%" in revision[0]["reason"]


def test_old_completed_topics_need_revision(db):
    sid = db.add_subject("Maths")
    tid = db.add_topic(sid, "Matrices")
    db.set_topic_status(tid, "completed")
    progress = ProgressService(db)

    assert progress.revision_needed() == []  # just finished
    later = datetime.now() + timedelta(days=10)
    items = progress.revision_needed(now=later)
    assert items and items[0]["topic"] == "Matrices"


def test_recording_a_quiz_marks_topics_in_progress(db):
    sid = db.add_subject("C")
    db.add_topic(sid, "Loops")
    ProgressService(db).record_quiz_result("C", "Loops", [{"topic": "Loops", "question": "q", "correct": True}])
    assert db.list_topics(sid)[0]["status"] == "in_progress"


def test_database_errors_become_friendly(tmp_path):
    from services.errors import DatabaseError

    blocked = tmp_path / "afile"
    blocked.write_text("I am a file, not a folder")
    with pytest.raises(DatabaseError):
        Database(blocked / "inside" / "x.db")
    assert sqlite3  # (imported to show we use the real sqlite3 module)
