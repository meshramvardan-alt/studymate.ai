import httpx
import openai
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.runnables import RunnableLambda

from services.errors import LLMError, MissingAPIKeyError
from services.llm_service import LLMService, friendly_error, parse_json_object

REQUEST = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


def _response(status):
    return httpx.Response(status, request=REQUEST)


# ----------------------------------------------------------- JSON parsing
def test_parse_plain_fenced_and_wrapped_json():
    assert parse_json_object('{"a": 1}') == {"a": 1}
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Sure! Here it is:\n{"a": {"b": 2}}\nHope that helps.') == {"a": {"b": 2}}


@pytest.mark.parametrize("bad", ["", "no json here", "{broken", "[1, 2, 3]"])
def test_parse_rejects_non_objects(bad):
    with pytest.raises(LLMError):
        parse_json_object(bad)


# ------------------------------------------------------- friendly errors
def test_openai_errors_become_helpful_messages():
    auth = friendly_error(openai.AuthenticationError("bad key", response=_response(401), body=None))
    assert "api key" in auth.user_message.lower()

    limit = friendly_error(openai.RateLimitError("slow down", response=_response(429), body=None))
    assert "rate limit" in limit.user_message.lower() or "credit" in limit.user_message.lower()

    offline = friendly_error(openai.APIConnectionError(request=REQUEST))
    assert "internet" in offline.user_message.lower()

    missing = friendly_error(openai.NotFoundError("no model", response=_response(404), body=None))
    assert "OPENAI_CHAT_MODEL" in missing.user_message

    other = friendly_error(RuntimeError("weird"))
    assert "weird" in other.user_message


# ------------------------------------------------------------ the service
def test_missing_key_is_reported_clearly():
    service = LLMService(api_key="")
    assert not service.is_configured
    with pytest.raises(MissingAPIKeyError):
        service.generate_text("system", "user")


def test_placeholder_key_counts_as_missing():
    assert not LLMService(api_key="your-openai-api-key-here").is_configured


def test_generate_text_returns_model_reply():
    service = LLMService("", chat_model=FakeListChatModel(responses=["  Hello student  "]))
    assert service.generate_text("system", "user", history=[("user", "hi"), ("assistant", "hello")]) == "Hello student"


def test_generate_json_retries_once_on_bad_output():
    model = FakeListChatModel(responses=["this is not json", '{"questions": []}'])
    assert LLMService("", chat_model=model).generate_json("system", "user") == {"questions": []}


def test_generate_json_gives_up_after_two_bad_replies():
    model = FakeListChatModel(responses=["nope", "still nope"])
    with pytest.raises(LLMError):
        LLMService("", chat_model=model).generate_json("system", "user")


def test_api_failures_are_translated():
    def fail(_messages):
        raise openai.RateLimitError("quota", response=_response(429), body=None)

    service = LLMService("", chat_model=RunnableLambda(fail))
    with pytest.raises(LLMError) as info:
        service.generate_text("system", "user")
    assert "rate limit" in info.value.user_message.lower() or "credit" in info.value.user_message.lower()


def test_empty_reply_is_an_error():
    service = LLMService("", chat_model=FakeListChatModel(responses=["   "]))
    with pytest.raises(LLMError):
        service.generate_text("system", "user")
