"""The Flashcard agent: turns a topic or your PDFs into question-answer cards."""

from __future__ import annotations

from typing import Any

from prompts.prompts import flashcard_prompt
from services.errors import LLMError
from services.validation import validate_count, validate_text


class FlashcardAgent:
    def __init__(self, llm) -> None:
        self.llm = llm

    def generate(
        self, subject: str, topic: str, count: int = 10, context: str | None = None
    ) -> list[dict[str, str]]:
        subject = validate_text(subject, "subject", min_len=1, max_len=120)
        topic = validate_text(topic, "topic", min_len=2, max_len=500)
        count = validate_count(count, "Number of cards", low=1, high=30)
        system, user = flashcard_prompt(subject, topic, count, context)
        data = self.llm.generate_json(system, user, temperature=0.4)
        return self.parse_cards(data)[:count]

    @staticmethod
    def parse_cards(data: dict[str, Any]) -> list[dict[str, str]]:
        """Keep only cards that have both a question and an answer, without duplicates."""
        cards: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in data.get("cards", []) if isinstance(data, dict) else []:
            if not isinstance(item, dict):
                continue
            question = str(item.get("question", "")).strip()
            answer = str(item.get("answer", "")).strip()
            if not question or not answer or question.lower() in seen:
                continue
            seen.add(question.lower())
            cards.append({"question": question[:400], "answer": answer[:1200]})
        if not cards:
            raise LLMError("The AI did not produce any usable flashcards. Please try again.")
        return cards
