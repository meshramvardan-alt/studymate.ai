"""Talking to OpenAI through LangChain.

Everything that needs the AI calls LLMService. It does three jobs:
  1. generate_text(): get a normal text answer (chat style).
  2. generate_json(): get structured data (used for quizzes and flashcards).
  3. Turn scary API errors into short, friendly messages.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Sequence

import openai
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI

from services.errors import LLMError, MissingAPIKeyError

logger = logging.getLogger(__name__)

# Some newer "reasoning" models reject a custom temperature, so we leave it out for them.
_NO_TEMPERATURE_PREFIXES = ("o1", "o3", "o4", "gpt-5")


def friendly_error(exc: Exception) -> LLMError:
    """Convert an OpenAI exception into a short message a student can act on."""
    if isinstance(exc, openai.AuthenticationError):
        return LLMError(
            "OpenAI rejected your API key. Check that OPENAI_API_KEY is correct and active."
        )
    if isinstance(exc, openai.RateLimitError):
        return LLMError(
            "OpenAI says you have hit a rate limit or run out of credit. "
            "Wait a minute, or check your billing at platform.openai.com."
        )
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError)):
        return LLMError(
            "Could not reach OpenAI. Check your internet connection and try again."
        )
    if isinstance(exc, openai.NotFoundError):
        return LLMError(
            "OpenAI could not find the selected model. Check OPENAI_CHAT_MODEL in your .env file."
        )
    if isinstance(exc, openai.BadRequestError):
        return LLMError(f"OpenAI could not process this request: {getattr(exc, 'message', exc)}")
    if isinstance(exc, openai.OpenAIError):
        return LLMError(f"OpenAI returned an error: {getattr(exc, 'message', exc)}")
    return LLMError(f"Unexpected AI error: {exc}")


def parse_json_object(text: str) -> dict[str, Any]:
    """Turn the model's reply into a Python dict.

    Models sometimes wrap JSON in ```json fences or add a sentence around it,
    so we try the clean way first and then look for the first {...} block.
    """
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("The AI reply was not in the expected format. Please try again.") from None
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            raise LLMError("The AI reply was not in the expected format. Please try again.") from None
    if not isinstance(data, dict):
        raise LLMError("The AI reply was not in the expected format. Please try again.")
    return data


class LLMService:
    """A thin, safe wrapper around ChatOpenAI."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout: int = 60,
        chat_model: Any | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model
        self.timeout = timeout
        self._injected_model = chat_model  # lets tests pass a fake model

    @property
    def is_configured(self) -> bool:
        key_ok = bool(self.api_key) and not self.api_key.lower().startswith("your")
        return key_ok or self._injected_model is not None

    def _build_model(self, temperature: float, json_mode: bool) -> Any:
        if self._injected_model is not None:
            return self._injected_model
        if not self.is_configured:
            raise MissingAPIKeyError()
        kwargs: dict[str, Any] = {
            "model": self.model,
            "api_key": self.api_key,
            "timeout": self.timeout,
            "max_retries": 2,
        }
        if not self.model.lower().startswith(_NO_TEMPERATURE_PREFIXES):
            kwargs["temperature"] = temperature
        model = ChatOpenAI(**kwargs)
        if json_mode:
            model = model.bind(response_format={"type": "json_object"})
        return model

    def _run(
        self,
        system: str,
        user: str,
        history: Sequence[tuple[str, str]] | None,
        temperature: float,
        json_mode: bool,
    ) -> str:
        messages: list[Any] = [SystemMessage(content=system)]
        for role, content in history or []:
            messages.append(HumanMessage(content=content) if role == "user" else AIMessage(content=content))
        messages.append(HumanMessage(content=user))

        # LangChain "pipe" syntax: model output flows into a parser that returns plain text.
        chain = self._build_model(temperature, json_mode) | StrOutputParser()
        try:
            return chain.invoke(messages).strip()
        except openai.OpenAIError as exc:
            logger.warning("OpenAI call failed: %s", exc)
            raise friendly_error(exc) from exc

    def generate_text(
        self,
        system: str,
        user: str,
        history: Sequence[tuple[str, str]] | None = None,
        temperature: float = 0.3,
    ) -> str:
        """Return a plain-text (Markdown) answer."""
        reply = self._run(system, user, history, temperature, json_mode=False)
        if not reply:
            raise LLMError("The AI returned an empty answer. Please try again.")
        return reply

    def generate_json(self, system: str, user: str, temperature: float = 0.4) -> dict[str, Any]:
        """Return a dict. Retries once if the first reply cannot be parsed."""
        json_system = system + "\n\nReturn ONLY one valid JSON object. No text before or after it."
        last_error: LLMError | None = None
        for _ in range(2):
            reply = self._run(json_system, user, None, temperature, json_mode=True)
            try:
                return parse_json_object(reply)
            except LLMError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error
