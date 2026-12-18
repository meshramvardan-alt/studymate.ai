"""The Study Planner agent: reads your syllabus and progress from the database
and asks the planner service to create a day-by-day plan."""

from __future__ import annotations

from datetime import date

from database.db import Database
from services.errors import InputValidationError
from services.planner_service import StudyPlan, SubjectInput, TopicInput, build_plan
from services.progress_service import ProgressService


class PlannerAgent:
    def __init__(self, db: Database, progress: ProgressService) -> None:
        self.db = db
        self.progress = progress

    def create_plan(self, hours_per_day: float, start: date | None = None) -> StudyPlan:
        subjects = self.db.list_subjects()
        topics = self.db.list_topics()
        if not subjects or not topics:
            raise InputValidationError(
                "Add at least one subject with topics first (or load the sample syllabus), "
                "then create your plan."
            )
        weak = {(w["subject"].lower(), w["topic"].lower()) for w in self.progress.weak_topics()}

        inputs: list[SubjectInput] = []
        for subject in subjects:
            mine = [
                TopicInput(
                    name=t["name"],
                    status=t["status"],
                    weak=(subject["name"].lower(), t["name"].lower()) in weak,
                )
                for t in topics
                if t["subject_id"] == subject["id"]
            ]
            if not mine:
                continue
            exam = date.fromisoformat(subject["exam_date"]) if subject["exam_date"] else None
            inputs.append(SubjectInput(subject["name"], exam, mine))

        if not inputs:
            raise InputValidationError("Your subjects do not have any topics yet. Add some topics first.")
        return build_plan(inputs, hours_per_day, start=start)

    def save_plan(self, plan: StudyPlan) -> int:
        return self.db.save_plan(plan.hours_per_day, plan.to_dicts())
