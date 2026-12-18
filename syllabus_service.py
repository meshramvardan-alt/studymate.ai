"""Loading syllabus data (subjects and topics) into the database."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from database.db import Database
from services.errors import InputValidationError


def parse_topic_lines(text: str) -> list[str]:
    """Turn a pasted block of text (one topic per line) into a clean list.

    Leading bullets or numbers such as "1." or "-" are removed, and duplicates are dropped.
    """
    topics: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        while line and (line[0] in "-*•" or (line[0].isdigit() and "." in line[:4])):
            line = line.split(".", 1)[1].strip() if line[0].isdigit() else line[1:].strip()
        if len(line) < 2 or line.lower() in seen:
            continue
        seen.add(line.lower())
        topics.append(line[:150])
    return topics


def load_sample_syllabus(
    db: Database, path: Path, today: date | None = None
) -> dict[str, int]:
    """Add the sample subjects, topics and exam dates. Existing subjects are left alone."""
    today = today or date.today()
    try:
        data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputValidationError(f"The sample syllabus file could not be read: {exc}") from exc

    added_subjects = added_topics = skipped = 0
    for subject in data.get("subjects", []):
        if db.get_subject_by_name(subject["name"]):
            skipped += 1
            continue
        exam = today + timedelta(days=int(subject.get("exam_in_days", 30)))
        subject_id = db.add_subject(subject["name"], exam)
        added_subjects += 1
        for topic in subject.get("topics", []):
            db.add_topic(subject_id, topic)
            added_topics += 1
    return {"subjects": added_subjects, "topics": added_topics, "skipped": skipped}
