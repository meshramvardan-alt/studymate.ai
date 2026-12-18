"""The study planner. It is plain Python logic (no AI), so it always works,
even without an API key, and gives the same answer for the same input.

How it works, in simple steps:
  1. Every topic that is not finished becomes a "learn" task (not started = 1.5 h,
     in progress = 1 h, weak in quizzes = +0.5 h).
  2. Finished and weak topics also get a short 0.5 h "revise" task.
  3. Day by day, we hand out 1-hour study sessions. The subject whose exam is
     closest relative to the work still left gets the next session (that is
     called "pressure"). Revision is used to fill spare time.
  4. If a subject cannot fit before its exam, we warn you clearly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from services.validation import validate_hours

BLOCK = 0.5  # we plan in half-hour blocks
SESSION_BLOCKS = 2  # a study session is up to 1 hour, so you are not switching subject every 30 minutes
HOURS_NOT_STARTED = 1.5
HOURS_IN_PROGRESS = 1.0
WEAK_EXTRA_HOURS = 0.5
REVISION_HOURS = 0.5


@dataclass
class TopicInput:
    name: str
    status: str = "not_started"  # not_started | in_progress | completed
    weak: bool = False


@dataclass
class SubjectInput:
    name: str
    exam_date: date | None
    topics: list[TopicInput]


@dataclass
class PlanItem:
    subject: str
    topic: str
    hours: float
    kind: str  # "learn" or "revise"


@dataclass
class DayPlan:
    day: date
    items: list[PlanItem] = field(default_factory=list)

    @property
    def total_hours(self) -> float:
        return sum(i.hours for i in self.items)


@dataclass
class StudyPlan:
    hours_per_day: float
    days: list[DayPlan]
    warnings: list[str]

    def to_dicts(self) -> list[dict[str, Any]]:
        return [
            {
                "date": d.day.isoformat(),
                "items": [
                    {"subject": i.subject, "topic": i.topic, "hours": i.hours, "kind": i.kind}
                    for i in d.items
                ],
            }
            for d in self.days
        ]


@dataclass
class _Task:
    subject: str
    topic: str
    kind: str
    remaining: float


@dataclass
class _SubjectState:
    name: str
    exam_date: date | None
    learn: list[_Task]
    revise: list[_Task]

    def learn_hours(self) -> float:
        return sum(t.remaining for t in self.learn)


def _days_left(state: _SubjectState, day: date, horizon_end: date) -> int:
    end = state.exam_date or horizon_end
    return max((end - day).days, 0)


def _build_states(subjects: list[SubjectInput], start: date, warnings: list[str]) -> list[_SubjectState]:
    states: list[_SubjectState] = []
    for subject in subjects:
        if subject.exam_date is not None and subject.exam_date <= start:
            warnings.append(
                f"'{subject.name}': the exam date is today or already passed, so it was left out of the plan."
            )
            continue
        learn: list[_Task] = []
        revise: list[_Task] = []
        for topic in subject.topics:
            if topic.status != "completed":
                hours = HOURS_NOT_STARTED if topic.status == "not_started" else HOURS_IN_PROGRESS
                if topic.weak:
                    hours += WEAK_EXTRA_HOURS
                learn.append(_Task(subject.name, topic.name, "learn", hours))
            revise.append(_Task(subject.name, topic.name, "revise", REVISION_HOURS))
        # Revise weak topics first, then the rest.
        weak_names = {t.name for t in subject.topics if t.weak}
        revise.sort(key=lambda t: t.topic not in weak_names)
        states.append(_SubjectState(subject.name, subject.exam_date, learn, revise))
    return states


def build_plan(
    subjects: list[SubjectInput],
    hours_per_day: float,
    start: date | None = None,
    max_days: int = 60,
    default_horizon: int = 14,
) -> StudyPlan:
    """Create a day-by-day plan. See the module docstring for the idea."""
    hours_per_day = validate_hours(hours_per_day)
    start = start or date.today()
    warnings: list[str] = []
    states = _build_states(subjects, start, warnings)

    if not states:
        return StudyPlan(hours_per_day, [], warnings or ["There is nothing to plan yet."])

    exam_dates = [s.exam_date for s in states if s.exam_date]
    horizon_end = max(exam_dates) if exam_dates else start + timedelta(days=default_horizon)
    if (horizon_end - start).days > max_days:
        horizon_end = start + timedelta(days=max_days)
        warnings.append(f"The plan covers only the next {max_days} days. Re-create it later to see further ahead.")

    blocks_per_day = int(hours_per_day / BLOCK)
    days: list[DayPlan] = []
    current = start

    while current < horizon_end:
        remaining_blocks = blocks_per_day
        merged: dict[tuple[str, str, str], PlanItem] = {}

        while remaining_blocks > 0:
            state = _pick_subject(states, current, horizon_end)
            if state is None:
                break
            queue = state.learn if state.learn_hours() > 0 else state.revise
            task = next((t for t in queue if t.remaining > 0), None)
            if task is None:
                break
            blocks = min(SESSION_BLOCKS, remaining_blocks, max(int(round(task.remaining / BLOCK)), 1))
            hours = blocks * BLOCK
            task.remaining = max(task.remaining - hours, 0)
            key = (task.subject, task.topic, task.kind)
            if key in merged:
                merged[key].hours += hours
            else:
                merged[key] = PlanItem(task.subject, task.topic, hours, task.kind)
            remaining_blocks -= blocks

        days.append(DayPlan(current, list(merged.values())))
        current += timedelta(days=1)

    for state in states:
        left = state.learn_hours()
        if left > 0 and state.exam_date and state.exam_date <= horizon_end:
            warnings.append(
                f"'{state.name}': about {left:g} hours of study could not fit before the exam on "
                f"{state.exam_date:%d %b %Y}. Increase your daily hours or start earlier."
            )
    return StudyPlan(hours_per_day, days, warnings)


def _pick_subject(states: list[_SubjectState], day: date, horizon_end: date) -> _SubjectState | None:
    """Choose which subject gets the next study session."""
    candidates = [s for s in states if _days_left(s, day, horizon_end) > 0]

    learning = [s for s in candidates if s.learn_hours() > 0]
    if learning:
        # Highest pressure = most work left per day left. Ties: earlier exam first.
        return max(
            learning,
            key=lambda s: (
                s.learn_hours() / max(_days_left(s, day, horizon_end), 1),
                -_days_left(s, day, horizon_end),
            ),
        )
    revising = [s for s in candidates if any(t.remaining > 0 for t in s.revise)]
    if revising:
        return min(revising, key=lambda s: _days_left(s, day, horizon_end))
    return None
