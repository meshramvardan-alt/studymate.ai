"""SQLite database for StudyMate AI.

SQLite stores everything in ONE file on your computer (no server to install).
This module is the only place that contains SQL. The rest of the app calls
the simple methods of the Database class, such as add_subject() or
record_quiz().
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from services.errors import DatabaseError, InputValidationError

TOPIC_STATUSES = ("not_started", "in_progress", "completed")

SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    exam_date  TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id   INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    name         TEXT NOT NULL COLLATE NOCASE,
    status       TEXT NOT NULL DEFAULT 'not_started'
                 CHECK (status IN ('not_started', 'in_progress', 'completed')),
    last_studied TEXT,
    UNIQUE (subject_id, name)
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    subject       TEXT NOT NULL,
    topic         TEXT,
    num_questions INTEGER NOT NULL,
    score         INTEGER NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quiz_answers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    subject    TEXT NOT NULL,
    topic      TEXT NOT NULL,
    question   TEXT NOT NULL,
    correct    INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flashcards (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    subject        TEXT,
    topic          TEXT,
    question       TEXT NOT NULL,
    answer         TEXT NOT NULL,
    source         TEXT,
    times_reviewed INTEGER NOT NULL DEFAULT 0,
    times_known    INTEGER NOT NULL DEFAULT 0,
    last_result    TEXT,
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    sha256      TEXT NOT NULL UNIQUE,
    pages       INTEGER NOT NULL,
    chunks      INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS study_plans (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TEXT NOT NULL,
    hours_per_day REAL NOT NULL,
    plan_json     TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """A small wrapper around one SQLite file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._init_schema()
        except (OSError, sqlite3.Error) as exc:
            raise DatabaseError(f"Could not open the study database at {self.path}: {exc}") from exc

    # ------------------------------------------------------------------ basics
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit on success, roll back on error, always close."""
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise DatabaseError(f"Database problem: {exc}") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self._rows(sql, params)
        return rows[0] if rows else None

    # ---------------------------------------------------------------- subjects
    def add_subject(self, name: str, exam_date: date | None = None) -> int:
        name = name.strip()
        if not name:
            raise InputValidationError("Please enter a subject name.")
        if self.get_subject_by_name(name):
            raise InputValidationError(f"The subject '{name}' already exists.")
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO subjects (name, exam_date, created_at) VALUES (?, ?, ?)",
                (name, exam_date.isoformat() if exam_date else None, _now()),
            )
            return int(cur.lastrowid)

    def get_subject_by_name(self, name: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM subjects WHERE name = ?", (name.strip(),))

    def list_subjects(self) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM subjects ORDER BY name")

    def set_exam_date(self, subject_id: int, exam_date: date | None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE subjects SET exam_date = ? WHERE id = ?",
                (exam_date.isoformat() if exam_date else None, subject_id),
            )

    def delete_subject(self, subject_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))

    # ------------------------------------------------------------------ topics
    def add_topic(self, subject_id: int, name: str) -> int:
        """Add a topic. If it already exists, return the existing id."""
        name = name.strip()
        if not name:
            raise InputValidationError("Please enter a topic name.")
        existing = self._one(
            "SELECT id FROM topics WHERE subject_id = ? AND name = ?", (subject_id, name)
        )
        if existing:
            return int(existing["id"])
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO topics (subject_id, name) VALUES (?, ?)", (subject_id, name)
            )
            return int(cur.lastrowid)

    def list_topics(self, subject_id: int | None = None) -> list[dict[str, Any]]:
        sql = (
            "SELECT t.id, t.subject_id, s.name AS subject, t.name, t.status, t.last_studied "
            "FROM topics t JOIN subjects s ON s.id = t.subject_id"
        )
        params: tuple[Any, ...] = ()
        if subject_id is not None:
            sql += " WHERE t.subject_id = ?"
            params = (subject_id,)
        sql += " ORDER BY s.name, t.id"
        return self._rows(sql, params)

    def set_topic_status(self, topic_id: int, status: str) -> None:
        if status not in TOPIC_STATUSES:
            raise InputValidationError(f"Unknown topic status '{status}'.")
        studied = _now() if status in ("in_progress", "completed") else None
        with self._connect() as conn:
            conn.execute(
                "UPDATE topics SET status = ?, last_studied = COALESCE(?, last_studied) WHERE id = ?",
                (status, studied, topic_id),
            )

    def touch_topic(self, subject: str, topic: str) -> None:
        """Note that a topic was just practised.

        not_started becomes in_progress; completed topics stay completed.
        """
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE topics
                   SET status = CASE WHEN status = 'not_started' THEN 'in_progress' ELSE status END,
                       last_studied = ?
                 WHERE name = ?
                   AND subject_id = (SELECT id FROM subjects WHERE name = ?)
                """,
                (_now(), topic.strip(), subject.strip()),
            )

    def delete_topic(self, topic_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM topics WHERE id = ?", (topic_id,))

    # -------------------------------------------------------------------- quiz
    def record_quiz(self, subject: str, topic: str | None, answers: list[dict[str, Any]]) -> int:
        """Save one finished quiz.

        answers: [{"topic": str, "question": str, "correct": bool}, ...]
        """
        if not answers:
            raise InputValidationError("There are no quiz answers to save.")
        score = sum(1 for a in answers if a["correct"])
        now = _now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO quiz_attempts (subject, topic, num_questions, score, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (subject, topic, len(answers), score, now),
            )
            attempt_id = int(cur.lastrowid)
            conn.executemany(
                "INSERT INTO quiz_answers (attempt_id, subject, topic, question, correct, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (attempt_id, subject, a["topic"], a["question"], 1 if a["correct"] else 0, now)
                    for a in answers
                ],
            )
            return attempt_id

    def list_quiz_attempts(self, limit: int = 20) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM quiz_attempts ORDER BY id DESC LIMIT ?", (limit,)
        )

    def topic_accuracy(self) -> list[dict[str, Any]]:
        """Quiz accuracy per (subject, topic), lowest first."""
        return self._rows(
            """
            SELECT subject, topic,
                   COUNT(*)      AS total,
                   SUM(correct)  AS correct,
                   ROUND(100.0 * SUM(correct) / COUNT(*), 1) AS accuracy
              FROM quiz_answers
             GROUP BY subject, topic
             ORDER BY accuracy ASC, total DESC
            """
        )

    # --------------------------------------------------------------- flashcards
    def add_flashcards(
        self,
        cards: list[dict[str, str]],
        subject: str | None = None,
        topic: str | None = None,
        source: str | None = None,
    ) -> int:
        now = _now()
        rows = [
            (subject, topic, c["question"], c["answer"], source, now)
            for c in cards
            if c.get("question") and c.get("answer")
        ]
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO flashcards (subject, topic, question, answer, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
        return len(rows)

    def list_flashcards(
        self, subject: str | None = None, only_due: bool = False
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM flashcards"
        clauses: list[str] = []
        params: list[Any] = []
        if subject:
            clauses.append("subject = ?")
            params.append(subject)
        if only_due:
            clauses.append("(times_reviewed = 0 OR last_result = 'again')")
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id"
        return self._rows(sql, tuple(params))

    def record_flashcard_review(self, card_id: int, knew_it: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE flashcards SET times_reviewed = times_reviewed + 1, "
                "times_known = times_known + ?, last_result = ? WHERE id = ?",
                (1 if knew_it else 0, "known" if knew_it else "again", card_id),
            )

    def delete_flashcard(self, card_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM flashcards WHERE id = ?", (card_id,))

    def flashcard_stats(self) -> dict[str, int]:
        row = self._one(
            "SELECT COUNT(*) AS total, "
            "SUM(CASE WHEN times_reviewed = 0 OR last_result = 'again' THEN 1 ELSE 0 END) AS due "
            "FROM flashcards"
        )
        return {"total": int(row["total"] or 0), "due": int(row["due"] or 0)} if row else {"total": 0, "due": 0}

    # --------------------------------------------------------------- documents
    def add_document(self, name: str, sha256: str, pages: int, chunks: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO documents (name, sha256, pages, chunks, uploaded_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, sha256, pages, chunks, _now()),
            )
            return int(cur.lastrowid)

    def set_document_chunks(self, doc_id: int, chunks: int) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE documents SET chunks = ? WHERE id = ?", (chunks, doc_id))

    def get_document_by_hash(self, sha256: str) -> dict[str, Any] | None:
        return self._one("SELECT * FROM documents WHERE sha256 = ?", (sha256,))

    def list_documents(self) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM documents ORDER BY id DESC")

    def delete_document(self, doc_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # ------------------------------------------------------------------- plans
    def save_plan(self, hours_per_day: float, plan: list[dict[str, Any]]) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO study_plans (created_at, hours_per_day, plan_json) VALUES (?, ?, ?)",
                (_now(), hours_per_day, json.dumps(plan)),
            )
            return int(cur.lastrowid)

    def latest_plan(self) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM study_plans ORDER BY id DESC LIMIT 1")
        if not row:
            return None
        row["plan"] = json.loads(row.pop("plan_json"))
        return row
