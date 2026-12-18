from datetime import date, timedelta

import pytest

from agents.planner_agent import PlannerAgent
from database.db import Database
from services.errors import InputValidationError
from services.planner_service import SubjectInput, TopicInput, build_plan
from services.progress_service import ProgressService

START = date(2026, 12, 18)


def _subject(name, days_to_exam, topics, status="not_started", weak=()):
    exam = START + timedelta(days=days_to_exam) if days_to_exam is not None else None
    return SubjectInput(name, exam, [TopicInput(t, status, t in weak) for t in topics])


def _items(plan, subject=None, kind=None):
    return [
        (d.day, i)
        for d in plan.days
        for i in d.items
        if (subject is None or i.subject == subject) and (kind is None or i.kind == kind)
    ]


def test_no_day_exceeds_the_available_hours():
    plan = build_plan(
        [_subject("C", 20, [f"t{i}" for i in range(8)]), _subject("Maths", 25, [f"m{i}" for i in range(8)])],
        hours_per_day=3,
        start=START,
    )
    assert plan.days
    assert all(day.total_hours <= 3 for day in plan.days)


def test_nothing_is_scheduled_on_or_after_the_exam_day():
    plan = build_plan(
        [_subject("C", 5, ["Loops", "Pointers"]), _subject("Maths", 30, ["Matrices"])],
        hours_per_day=4,
        start=START,
    )
    exam_c = START + timedelta(days=5)
    assert all(day < exam_c for day, _ in _items(plan, "C"))
    assert max(day for day, _ in _items(plan, "Maths")) < START + timedelta(days=30)


def test_every_unfinished_topic_gets_its_full_learning_time_when_there_is_room():
    plan = build_plan([_subject("C", 20, ["Loops", "Pointers"])], hours_per_day=3, start=START)
    learn = {}
    for _, item in _items(plan, "C", "learn"):
        learn[item.topic] = learn.get(item.topic, 0) + item.hours
    assert learn == {"Loops": 1.5, "Pointers": 1.5}
    assert not plan.warnings


def test_weak_topics_get_extra_time_and_in_progress_needs_less():
    weak = build_plan([_subject("C", 20, ["Pointers"], weak={"Pointers"})], 3, START)
    started = build_plan([_subject("C", 20, ["Pointers"], status="in_progress")], 3, START)
    total = lambda plan: sum(i.hours for _, i in _items(plan, kind="learn"))
    assert total(weak) == 2.0
    assert total(started) == 1.0


def test_completed_topics_are_only_revised():
    plan = build_plan([_subject("C", 10, ["Loops"], status="completed")], 2, START)
    assert _items(plan, kind="learn") == []
    assert _items(plan, kind="revise")


def test_warns_when_there_is_not_enough_time():
    plan = build_plan([_subject("C", 2, [f"t{i}" for i in range(10)])], hours_per_day=1, start=START)
    assert any("could not fit" in w for w in plan.warnings)
    assert all(day.total_hours <= 1 for day in plan.days)


def test_past_or_same_day_exam_is_left_out_with_a_warning():
    plan = build_plan([_subject("Old", 0, ["x"]), _subject("C", 10, ["Loops"])], 2, START)
    assert any("Old" in w for w in plan.warnings)
    assert not _items(plan, "Old")
    assert _items(plan, "C")


def test_subjects_without_exam_dates_use_a_default_two_week_window():
    plan = build_plan([_subject("Hobby", None, ["Chess"])], 2, START)
    assert len(plan.days) == 14


def test_empty_input_gives_empty_plan_and_bad_hours_are_rejected():
    plan = build_plan([], 2, START)
    assert plan.days == [] and plan.warnings
    with pytest.raises(InputValidationError):
        build_plan([_subject("C", 5, ["x"])], hours_per_day=0, start=START)


def test_plan_converts_to_plain_dicts_for_saving():
    plan = build_plan([_subject("C", 5, ["Loops"])], 2, START)
    data = plan.to_dicts()
    assert data[0]["date"] == START.isoformat()
    assert {"subject", "topic", "hours", "kind"} <= set(data[0]["items"][0])


# ------------------------------------------------------------ PlannerAgent
@pytest.fixture()
def planner(tmp_path):
    db = Database(tmp_path / "plan.db")
    return PlannerAgent(db, ProgressService(db)), db


def test_agent_needs_a_syllabus_first(planner):
    agent, _ = planner
    with pytest.raises(InputValidationError):
        agent.create_plan(3, START)


def test_agent_uses_quiz_results_to_flag_weak_topics(planner):
    agent, db = planner
    sid = db.add_subject("C", START + timedelta(days=20))
    db.add_topic(sid, "Pointers")
    db.add_topic(sid, "Loops")
    db.record_quiz("C", None, [{"topic": "Pointers", "question": "q", "correct": False}])

    plan = agent.create_plan(4, START)
    learn = {}
    for _, item in _items(plan, kind="learn"):
        learn[item.topic] = learn.get(item.topic, 0) + item.hours
    assert learn["Pointers"] == 2.0 and learn["Loops"] == 1.5

    agent.save_plan(plan)
    assert db.latest_plan()["plan"][0]["date"] == START.isoformat()
