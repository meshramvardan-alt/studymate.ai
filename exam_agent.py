"""The Exam Preparation agent: practice questions, answers and revision notes."""

from __future__ import annotations

from prompts.prompts import EXAM_TYPES, exam_prompt
from services.errors import InputValidationError
from services.validation import validate_count, validate_text

# These types produce a whole paper or summary, so "how many questions" does not apply.
FIXED_SIZE_TYPES = {"University practice paper", "Revision summary", "Topic-wise important questions"}


class ExamAgent:
    def __init__(self, llm) -> None:
        self.llm = llm

    @property
    def kinds(self) -> list[str]:
        return list(EXAM_TYPES)

    @staticmethod
    def needs_count(kind: str) -> bool:
        return kind not in FIXED_SIZE_TYPES

    def generate(
        self,
        kind: str,
        subject: str,
        topic: str,
        count: int = 5,
        context: str | None = None,
    ) -> str:
        """Create exam material. Pass `context` to ground it in uploaded PDFs."""
        if kind not in EXAM_TYPES:
            raise InputValidationError(f"Unknown exam material type: {kind}")
        subject = validate_text(subject, "subject", min_len=1, max_len=120)
        topic = validate_text(topic, "topic", min_len=2, max_len=1500)
        count = validate_count(count, "Number of questions", low=1, high=15)
        system, user = exam_prompt(kind, subject, topic, count, context)
        return self.llm.generate_text(system, user, temperature=0.4)
