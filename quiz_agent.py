"""The Quiz agent: writes multiple-choice questions and checks the answers.

The AI writes the questions (as JSON). Grading is done by plain Python, so a
score is never "guessed" by the AI.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from prompts.prompts import quiz_prompt
from services.errors import LLMError
from services.validation import validate_count, validate_text

DIFFICULTIES = ("Easy", "Medium", "Hard")


@dataclass
class QuizQuestion:
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    topic: str


@dataclass
class QuizResult:
    score: int
    total: int
    details: list[dict[str, Any]] = field(default_factory=list)
    by_topic: dict[str, tuple[int, int]] = field(default_factory=dict)  # topic -> (correct, total)

    @property
    def percent(self) -> int:
        return round(100 * self.score / self.total) if self.total else 0


class QuizAgent:
    def __init__(self, llm, rng: random.Random | None = None) -> None:
        self.llm = llm
        self.rng = rng or random.Random()

    def generate(
        self,
        subject: str,
        topics: list[str],
        num_questions: int = 5,
        difficulty: str = "Medium",
        context: str | None = None,
    ) -> list[QuizQuestion]:
        subject = validate_text(subject, "subject", min_len=1, max_len=120)
        num_questions = validate_count(num_questions, "Number of questions", low=1, high=15)
        topics = [t.strip() for t in topics if t and t.strip()]
        if not topics:
            topics = [subject]
        if difficulty not in DIFFICULTIES:
            difficulty = "Medium"

        system, user = quiz_prompt(subject, topics, num_questions, difficulty, context)
        data = self.llm.generate_json(system, user, temperature=0.5)
        questions = self.parse_questions(data, allowed_topics=topics, rng=self.rng)
        return questions[:num_questions]

    @staticmethod
    def parse_questions(
        data: dict[str, Any], allowed_topics: list[str], rng: random.Random | None = None
    ) -> list[QuizQuestion]:
        """Check the AI's JSON carefully and drop any broken question."""
        rng = rng or random.Random()
        lookup = {t.lower(): t for t in allowed_topics}
        fallback_topic = allowed_topics[0] if len(allowed_topics) == 1 else "General"
        parsed: list[QuizQuestion] = []

        for item in data.get("questions", []) if isinstance(data, dict) else []:
            try:
                question = str(item["question"]).strip()
                options = [str(o).strip() for o in item["options"]]
                correct = int(item["correct_index"])
                explanation = str(item.get("explanation", "")).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if not question or len(options) != 4 or len(set(options)) != 4 or not all(options):
                continue
            if not 0 <= correct <= 3:
                continue
            topic = lookup.get(str(item.get("topic", "")).strip().lower(), fallback_topic)

            # AI models like to put the right answer first, so shuffle the options.
            order = list(range(4))
            rng.shuffle(order)
            parsed.append(
                QuizQuestion(
                    question=question,
                    options=[options[i] for i in order],
                    correct_index=order.index(correct),
                    explanation=explanation or "No explanation was provided.",
                    topic=topic,
                )
            )
        if not parsed:
            raise LLMError("The AI did not produce any usable quiz questions. Please try again.")
        return parsed

    @staticmethod
    def grade(questions: list[QuizQuestion], answers: dict[int, int | None]) -> QuizResult:
        """answers maps question number -> chosen option number (or None if skipped)."""
        details: list[dict[str, Any]] = []
        by_topic: dict[str, tuple[int, int]] = {}
        score = 0
        for index, q in enumerate(questions):
            chosen = answers.get(index)
            correct = chosen == q.correct_index
            score += int(correct)
            got, total = by_topic.get(q.topic, (0, 0))
            by_topic[q.topic] = (got + int(correct), total + 1)
            details.append(
                {
                    "index": index,
                    "question": q.question,
                    "topic": q.topic,
                    "chosen": chosen,
                    "correct_index": q.correct_index,
                    "correct": correct,
                    "explanation": q.explanation,
                }
            )
        return QuizResult(score=score, total=len(questions), details=details, by_topic=by_topic)
