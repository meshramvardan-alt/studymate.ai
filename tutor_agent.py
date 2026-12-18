"""The AI Tutor: explains concepts and solves problems in simple English."""

from __future__ import annotations

from typing import Sequence

from prompts.prompts import TUTOR_MODES, tutor_prompt
from services.validation import validate_text

MAX_HISTORY_MESSAGES = 8  # remember the last few messages so follow-up questions make sense


class TutorAgent:
    def __init__(self, llm) -> None:
        self.llm = llm

    @property
    def modes(self) -> list[str]:
        return list(TUTOR_MODES)

    def respond(
        self,
        message: str,
        mode: str = "Explain a concept",
        subject: str | None = None,
        history: Sequence[tuple[str, str]] | None = None,
    ) -> str:
        """Answer one student message. history = [("user"|"assistant", text), ...]"""
        message = validate_text(message, "question", min_len=2, max_len=3000)
        system, user = tutor_prompt(message, mode, subject)
        recent = list(history or [])[-MAX_HISTORY_MESSAGES:]
        return self.llm.generate_text(system, user, history=recent, temperature=0.3)
