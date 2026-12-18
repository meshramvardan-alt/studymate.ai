"""Turning raw database rows into the numbers shown on the dashboard."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from database.db import Database

WEAK_ACCURACY_PERCENT = 60.0


class ProgressService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def summary(self) -> dict[str, Any]:
        topics = self.db.list_topics()
        total = len(topics)
        completed = sum(1 for t in topics if t["status"] == "completed")
        in_progress = sum(1 for t in topics if t["status"] == "in_progress")
        attempts = self.db.list_quiz_attempts(limit=1000)
        questions = sum(a["num_questions"] for a in attempts)
        correct = sum(a["score"] for a in attempts)
        cards = self.db.flashcard_stats()
        return {
            "subjects": len(self.db.list_subjects()),
            "topics_total": total,
            "topics_completed": completed,
            "topics_in_progress": in_progress,
            "completion_percent": round(100 * completed / total) if total else 0,
            "quizzes_taken": len(attempts),
            "average_quiz_percent": round(100 * correct / questions) if questions else None,
            "flashcards_total": cards["total"],
            "flashcards_due": cards["due"],
            "documents": len(self.db.list_documents()),
        }

    def subject_progress(self, today: date | None = None) -> list[dict[str, Any]]:
        today = today or date.today()
        topics = self.db.list_topics()
        rows: list[dict[str, Any]] = []
        for subject in self.db.list_subjects():
            mine = [t for t in topics if t["subject_id"] == subject["id"]]
            done = sum(1 for t in mine if t["status"] == "completed")
            exam = date.fromisoformat(subject["exam_date"]) if subject["exam_date"] else None
            rows.append(
                {
                    "id": subject["id"],
                    "subject": subject["name"],
                    "exam_date": exam,
                    "days_left": (exam - today).days if exam else None,
                    "total": len(mine),
                    "completed": done,
                    "in_progress": sum(1 for t in mine if t["status"] == "in_progress"),
                    "percent": round(100 * done / len(mine)) if mine else 0,
                }
            )
        rows.sort(key=lambda r: (r["days_left"] is None, r["days_left"] if r["days_left"] is not None else 0))
        return rows

    def weak_topics(self, threshold: float = WEAK_ACCURACY_PERCENT, min_answers: int = 1) -> list[dict[str, Any]]:
        """Topics where quiz accuracy is below the threshold (lowest first)."""
        return [
            row
            for row in self.db.topic_accuracy()
            if row["total"] >= min_answers and row["accuracy"] < threshold
        ]

    def revision_needed(self, stale_days: int = 7, now: datetime | None = None) -> list[dict[str, Any]]:
        """Topics to revise: weak in quizzes, or finished a while ago."""
        now = now or datetime.now()
        items: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()

        for row in self.weak_topics():
            key = (row["subject"].lower(), row["topic"].lower())
            seen.add(key)
            items.append(
                {
                    "subject": row["subject"],
                    "topic": row["topic"],
                    "reason": f"Quiz accuracy is {row['accuracy']:.0f}% ({int(row['correct'])}/{row['total']})",
                }
            )
        cutoff = now - timedelta(days=stale_days)
        for topic in self.db.list_topics():
            if topic["status"] != "completed" or not topic["last_studied"]:
                continue
            key = (topic["subject"].lower(), topic["name"].lower())
            if key in seen:
                continue
            if datetime.fromisoformat(topic["last_studied"]) < cutoff:
                items.append(
                    {
                        "subject": topic["subject"],
                        "topic": topic["name"],
                        "reason": f"Not revised for more than {stale_days} days",
                    }
                )
        return items

    def record_quiz_result(
        self, subject: str, topic: str | None, answers: list[dict[str, Any]]
    ) -> int:
        """Save a quiz and mark the practised topics as 'in progress'."""
        attempt_id = self.db.record_quiz(subject, topic, answers)
        for name in {a["topic"] for a in answers}:
            self.db.touch_topic(subject, name)
        return attempt_id
