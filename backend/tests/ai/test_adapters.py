"""Provider adapters against stub SDK clients: request shape and error translation."""

from __future__ import annotations

from types import SimpleNamespace as NS
from typing import Any

import anthropic
import httpx
import openai
import pytest
from google.genai import errors as genai_errors

from app.ai.adapters.claude import ClaudeAdapter, extract_text
from app.ai.adapters.gemini import GeminiAdapter
from app.ai.adapters.openai import OpenAIAdapter
from app.ai.factory import build_llm_client
from app.ai.fake import FakeLLMClient
from app.ai.types import CompletionRequest, ProviderError
from app.schemas.llm.post import PostContent
from tests.conftest import make_settings

HTTP = httpx.Request("POST", "https://api.test")


def request(tier: str = "strong") -> CompletionRequest:
    return CompletionRequest("model-x", "sys", "usr", PostContent, tier, 0.4, 500, "post", {})  # type: ignore[arg-type]


def status_error(module: Any, status: int) -> Exception:
    return module.APIStatusError(  # type: ignore[no-any-return]
        "nope", response=httpx.Response(status, request=HTTP), body=None
    )


class Stream:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome

    async def __aenter__(self) -> Stream:
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def get_final_message(self) -> Any:
        return self.outcome


class ClaudeSDK:
    def __init__(self, outcome: Any) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.closed = False
        self.messages = NS(stream=lambda **kw: self._stream("stable", kw, outcome))
        self.beta = NS(messages=NS(stream=lambda **kw: self._stream("beta", kw, outcome)))

    def _stream(self, kind: str, kwargs: dict[str, Any], outcome: Any) -> Stream:
        self.calls.append((kind, kwargs))
        return Stream(outcome)

    async def close(self) -> None:
        self.closed = True


def claude_message(stop: str = "end_turn") -> Any:
    return NS(
        stop_reason=stop,
        content=[NS(type="thinking"), NS(type="text", text='{"a":1}')],
        usage=NS(input_tokens=11, output_tokens=7),
        model="model-x-001",
    )


async def test_claude_uses_native_json_schema_without_sampling_or_forced_tools() -> None:
    sdk = ClaudeSDK(claude_message())
    adapter = ClaudeAdapter(make_settings(), sdk)
    result = await adapter.complete(request())
    assert (result.text, result.input_tokens, result.output_tokens) == ('{"a":1}', 11, 7)
    kind, kwargs = sdk.calls[0]
    assert kind == "beta" and kwargs["fallbacks"] == "default" and kwargs["betas"]
    output = kwargs["output_config"]["format"]
    assert output["type"] == "json_schema" and output["schema"]["additionalProperties"] is False
    assert "temperature" not in kwargs and "tool_choice" not in kwargs

    await adapter.complete(request("fast"))
    assert sdk.calls[1][0] == "stable" and "fallbacks" not in sdk.calls[1][1]
    await adapter.aclose()
    assert sdk.closed


async def test_claude_temperature_is_configurable() -> None:
    sdk = ClaudeSDK(claude_message())
    settings = make_settings(claude_send_temperature=True, claude_server_fallback=False)
    await ClaudeAdapter(settings, sdk).complete(request())
    assert sdk.calls[0][0] == "stable" and sdk.calls[0][1]["temperature"] == 0.4


def test_claude_discards_text_before_a_fallback_block() -> None:
    blocks = [NS(type="text", text="partial"), NS(type="fallback"), NS(type="text", text="{}")]
    assert extract_text(blocks) == "{}"


@pytest.mark.parametrize(
    ("outcome", "retryable"),
    [
        (status_error(anthropic, 429), True),
        (status_error(anthropic, 529), True),
        (status_error(anthropic, 400), False),
        (anthropic.APITimeoutError(request=HTTP), True),
        (claude_message("refusal"), False),
        (claude_message("max_tokens"), False),
    ],
)
async def test_claude_error_translation(outcome: Any, retryable: bool) -> None:
    with pytest.raises(ProviderError) as caught:
        await ClaudeAdapter(make_settings(), ClaudeSDK(outcome)).complete(request())
    assert caught.value.retryable is retryable


async def test_claude_has_no_embeddings() -> None:
    with pytest.raises(ProviderError):
        await ClaudeAdapter(make_settings(), ClaudeSDK(None)).embed("m", ["a"], 4)


def openai_sdk(outcome: Any, calls: list[dict[str, Any]]) -> Any:
    async def create(**kwargs: Any) -> Any:
        calls.append(kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def close() -> None:
        return None

    return NS(chat=NS(completions=NS(create=create)), embeddings=NS(create=create), close=close)


def openai_response(finish: str = "stop", content: str | None = "{}") -> Any:
    return NS(
        choices=[NS(finish_reason=finish, message=NS(content=content))],
        usage=NS(prompt_tokens=5, completion_tokens=3),
        model="gpt",
    )


async def test_openai_request_shape() -> None:
    calls: list[dict[str, Any]] = []
    adapter = OpenAIAdapter(make_settings(), openai_sdk(openai_response(), calls))
    result = await adapter.complete(request())
    assert (result.text, result.input_tokens, result.output_tokens) == ("{}", 5, 3)
    schema = calls[0]["response_format"]["json_schema"]
    assert schema["name"] == "PostContent" and "captions" in schema["schema"]["properties"]
    assert calls[0]["max_completion_tokens"] == 500 and calls[0]["temperature"] == 0.4
    await adapter.aclose()


async def test_openai_embeddings() -> None:
    calls: list[dict[str, Any]] = []
    response = NS(data=[NS(embedding=[0.1, 0.2])], usage=NS(prompt_tokens=2))
    adapter = OpenAIAdapter(make_settings(), openai_sdk(response, calls))
    result = await adapter.embed("emb", ["a"], 1536)
    assert result.vectors == [[0.1, 0.2]] and calls[0]["dimensions"] == 1536
    failing = OpenAIAdapter(make_settings(), openai_sdk(status_error(openai, 500), calls))
    with pytest.raises(ProviderError):
        await failing.embed("emb", ["a"], 4)


@pytest.mark.parametrize(
    ("outcome", "retryable"),
    [
        (status_error(openai, 503), True),
        (status_error(openai, 401), False),
        (openai.APITimeoutError(request=HTTP), True),
        (openai_response("length"), False),
        (openai_response("stop", None), False),
    ],
)
async def test_openai_error_translation(outcome: Any, retryable: bool) -> None:
    with pytest.raises(ProviderError) as caught:
        await OpenAIAdapter(make_settings(), openai_sdk(outcome, [])).complete(request())
    assert caught.value.retryable is retryable


def gemini_sdk(outcome: Any, calls: list[dict[str, Any]]) -> Any:
    async def call(**kwargs: Any) -> Any:
        calls.append(kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return NS(aio=NS(models=NS(generate_content=call, embed_content=call)))


async def test_gemini_request_shape_and_usage() -> None:
    calls: list[dict[str, Any]] = []
    usage = NS(prompt_token_count=9, candidates_token_count=4, thoughts_token_count=2)
    adapter = GeminiAdapter(make_settings(), gemini_sdk(NS(text="{}", usage_metadata=usage), calls))
    result = await adapter.complete(request())
    assert (result.input_tokens, result.output_tokens) == (9, 6)
    config = calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema["properties"]["captions"]
    assert await adapter.aclose() is None


async def test_gemini_embeddings() -> None:
    calls: list[dict[str, Any]] = []
    response = NS(embeddings=[NS(values=[0.5])])
    result = await GeminiAdapter(make_settings(), gemini_sdk(response, calls)).embed(
        "e", ["abcdefgh"], 1536
    )
    assert result.vectors == [[0.5]] and result.input_tokens == 2
    assert calls[0]["config"].output_dimensionality == 1536


def gemini_error(code: int) -> Exception:
    return genai_errors.APIError(code, {"error": {"message": "x", "status": "X"}})


@pytest.mark.parametrize(
    ("outcome", "retryable"),
    [
        (gemini_error(429), True),
        (gemini_error(400), False),
        (httpx.ConnectError("x"), True),
        (NS(text="", usage_metadata=None), False),
    ],
)
async def test_gemini_error_translation(outcome: Any, retryable: bool) -> None:
    adapter = GeminiAdapter(make_settings(), gemini_sdk(outcome, []))
    with pytest.raises(ProviderError) as caught:
        await adapter.complete(request())
    assert caught.value.retryable is retryable


async def test_factory_builds_only_configured_providers() -> None:
    def sessions() -> Any:
        raise AssertionError("not used")

    live = build_llm_client(
        make_settings(llm_mode="live", anthropic_api_key="a", gemini_api_key=""), sessions
    )
    assert set(live.adapters) == {"claude"}
    await live.aclose()
    everything = build_llm_client(
        make_settings(
            llm_mode="live",
            anthropic_api_key="a",
            openai_api_key="o",
            gemini_api_key="g",
            embedding_provider="gemini",
        ),
        sessions,
    )
    assert set(everything.adapters) == {"claude", "openai", "gemini"}
    assert isinstance(build_llm_client(make_settings(), sessions), FakeLLMClient)
