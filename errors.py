"""Custom error types.

Why custom errors? Each one carries a short, friendly message that the user
interface can show directly, instead of a scary Python traceback.
"""

from __future__ import annotations


class StudyMateError(Exception):
    """Base class for every expected, user-facing problem."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


class InputValidationError(StudyMateError):
    """The user typed or uploaded something we cannot accept."""


class MissingAPIKeyError(StudyMateError):
    """No OpenAI API key has been configured."""

    def __init__(self) -> None:
        super().__init__(
            "No OpenAI API key found. Add OPENAI_API_KEY to your .env file "
            "(see .env.example) or paste a key in the sidebar, then try again."
        )


class EmptyPDFError(StudyMateError):
    """The PDF has no pages or no text at all."""


class ScannedPDFError(StudyMateError):
    """The PDF looks like scanned images, so there is no text to read."""


class LLMError(StudyMateError):
    """The AI service failed or returned something unusable."""


class DatabaseError(StudyMateError):
    """Saving or loading study data failed."""
