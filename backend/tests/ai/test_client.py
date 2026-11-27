"""LLMClient: retries, backoff, fallback, repair, logging, concurrency and secrecy."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import pytest
from pydantic import BaseModel

from app.ai.client import LLMClient, LLMError, parse_output, provider_semaphore
from app.ai.fake import FakeAdapter
from app.ai.tracing import CallRecord, DatabaseRecorder, LangfuseTracer
from app.ai.types import (
    CompletionRequest,
    ProviderError,
    RawCompletion,
    RawEmbedding,
    RenderedPrompt,
)
from app.core.config import Settings
from tests.conftest import make_settings

PROMPT = RenderedPrompt("demo", "demo_v3", "system", "user")


class Answer(BaseModel):
    value: int


class Recorder:
    def __init__(self) -> None:
        self.calls: list[CallRecord] = []
        self.closed = False

    async def record(self, call: CallRecord) -> None:
        self.calls.append(call)

    def close(self) -> None:
        self.closed = True


def script(*steps: Any):  # type: ignore[no-untyped-def]
    """Each call consumes one step: raw text or an exception."""
    queue = list(steps)
    return lambda _: queue.pop(0)


def build(
    primary: Any = None, fallback: Any = None, settings: Settings | None = None
) -> tuple[LLMClient, Recorder, dict[str, FakeAdapter], list[float]]:
    config = settings or make_settings()
    adapters = {"claude": FakeAdapter(primary), "openai": FakeAdapter(fallback)}
    recorder, sleeps = Recorder(), []

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return LLMClient(config, adapters, recorder, sleep=sleep), recorder, adapters, sleeps


async def ask(client: LLMClient, **kwargs: Any) -> Answer:
    return await client.structured(PROMPT, Answer, tier="strong", **kwargs)


async def test_success_is_validated_and_logged_with_cost() -> None:
    client, recorder, _, _ = build(script('{"value": 7}'))
    job = uuid.uuid4()
    assert (await ask(client, step_name="s", job_id=job)).value == 7
    (call,) = recorder.calls
    assert (call.job_id, call.step, call.provider, call.model) == (
        job,
        "s",
        "claude",
        "fake-strong",
    )
    assert call.prompt_version == "demo_v3" and call.success and call.error is None
    assert call.cost_usd > 0 and call.latency_ms >= 0


async def test_code_fenced_json_is_accepted() -> None:
    assert parse_output('```json\n{"value": 3}\n```', Answer).value == 3


async def test_three_retries_with_growing_backoff_then_success() -> None:
    error = ProviderError("HTTP 503", retryable=True)
    client, recorder, adapters, sleeps = build(script(error, error, error, '{"value": 1}'))
    assert (await ask(client)).value == 1
    assert len(adapters["claude"].requests) == 4 and not adapters["openai"].requests
    assert [c.success for c in recorder.calls] == [False, False, False, True]
    assert len(sleeps) == 3
    for index, delay in enumerate(sleeps):
        assert 2**index <= delay <= 2**index * 1.5  # exponential plus jitter


async def test_falls_back_after_retries_are_exhausted() -> None:
    error = ProviderError("HTTP 429", retryable=True)
    client, recorder, adapters, _ = build(lambda _: error, script('{"value": 2}'))
    assert (await ask(client)).value == 2
    assert len(adapters["claude"].requests) == 4
    assert recorder.calls[-1].provider == "openai"


async def test_non_retryable_error_falls_back_immediately() -> None:
    client, _, adapters, sleeps = build(
        script(ProviderError("HTTP 400", retryable=False)), script('{"value": 2}')
    )
    await ask(client)
    assert len(adapters["claude"].requests) == 1 and sleeps == []


async def test_one_repair_attempt_sends_the_validation_error_back() -> None:
    client, recorder, adapters, _ = build(script('{"value": "many"}', '{"value": 5}'))
    assert (await ask(client)).value == 5
    repair = adapters["claude"].requests[1]
    assert "failed validation" in repair.user and "value:" in repair.user
    assert '{"value": "many"}' in repair.user
    assert [c.success for c in recorder.calls] == [False, True]
    assert recorder.calls[0].error and recorder.calls[0].error.startswith("validation:")


async def test_failed_repair_moves_to_fallback() -> None:
    client, _, adapters, _ = build(script("not json", "{}"), script('{"value": 9}'))
    assert (await ask(client)).value == 9
    assert len(adapters["claude"].requests) == 2


async def test_all_providers_failing_raises() -> None:
    def down(_: CompletionRequest) -> ProviderError:
        return ProviderError("down", retryable=False)

    client, _, _, _ = build(down, down)
    with pytest.raises(LLMError, match=r"claude: down.*openai: down"):
        await ask(client)


async def test_unconfigured_providers_are_reported() -> None:
    settings = make_settings(llm_mode="live", claude_model_strong="", llm_fallback="gemini")
    client, _, _, _ = build(settings=settings)
    with pytest.raises(LLMError, match=r"claude: not configured.*gemini: not configured"):
        await ask(client)


async def test_timeout_is_retryable() -> None:
    settings = make_settings(llm_timeout_sec=0.02, llm_max_retries=1)
    client, recorder, _, _ = build(settings=settings, fallback=script('{"value": 4}'))

    async def hang(request: CompletionRequest) -> RawCompletion:
        await asyncio.sleep(1)
        raise AssertionError("unreachable")

    client.adapters["claude"].complete = hang  # type: ignore[method-assign]
    assert (await ask(client)).value == 4
    assert [c.error for c in recorder.calls[:2]] == ["request timed out"] * 2


async def test_api_keys_never_reach_the_log() -> None:
    settings = make_settings(
        llm_mode="live",
        anthropic_api_key="sk-ant-SECRET123",
        claude_model_strong="m",
        openai_model_strong="n",
    )
    client, recorder, _, _ = build(
        script(ProviderError("bad key sk-ant-SECRET123", retryable=False)),
        script('{"value": 1}'),
        settings=settings,
    )
    await ask(client)
    assert recorder.calls[0].error == "bad key [redacted]"


async def test_per_provider_concurrency_limit() -> None:
    settings = make_settings(claude_max_concurrency=2)
    client, _, adapters, _ = build(settings=settings)
    active = peak = 0

    async def slow(request: CompletionRequest) -> RawCompletion:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return RawCompletion('{"value": 1}')

    adapters["claude"].complete = slow  # type: ignore[method-assign]
    # The registry is per event loop, so clear the entry other tests created.
    provider_semaphore("claude", 5)
    from app.ai import client as client_module

    client_module._semaphores.clear()
    await asyncio.gather(*(ask(client) for _ in range(6)))
    client_module._semaphores.clear()
    assert peak == 2


async def test_embeddings_batch_retry_and_validate() -> None:
    client, recorder, _, _ = build()
    vectors = await client.embed([f"text {i}" for i in range(100)])
    assert len(vectors) == 100 and all(len(v) == 1536 for v in vectors)
    assert [c.step for c in recorder.calls] == ["embed", "embed"]
    assert await client.embed([]) == []


async def test_embedding_errors() -> None:
    client, _, adapters, sleeps = build()
    attempts = [ProviderError("503", retryable=True)]

    async def flaky(model: str, texts: list[str], dims: int) -> RawEmbedding:
        if attempts:
            raise attempts.pop()
        return RawEmbedding([[1.0] * dims for _ in texts], 3)

    adapters["openai"].embed = flaky  # type: ignore[method-assign]
    assert len(await client.embed(["a"])) == 1 and len(sleeps) == 1

    async def wrong_shape(model: str, texts: list[str], dims: int) -> RawEmbedding:
        return RawEmbedding([[1.0]], 1)

    async def fatal(model: str, texts: list[str], dims: int) -> RawEmbedding:
        raise ProviderError("401", retryable=False)

    for broken, message in ((wrong_shape, "unexpected shape"), (fatal, "Embedding failed")):
        adapters["openai"].embed = broken  # type: ignore[method-assign]
        with pytest.raises(LLMError, match=message):
            await client.embed(["a"])
    client.adapters.pop("openai")
    with pytest.raises(LLMError, match="not configured"):
        await client.embed(["a"])


async def test_close_closes_recorder() -> None:
    client, recorder, _, _ = build()
    await client.aclose()
    assert recorder.closed


class Span:
    def __init__(self, sink: list[dict[str, Any]], values: dict[str, Any]) -> None:
        self.sink, self.values = sink, values

    def end(self) -> None:
        self.sink.append(self.values)


class Langfuse:
    def __init__(self) -> None:
        self.spans: list[dict[str, Any]] = []
        self.flushed = False
        self.broken = False

    def start_observation(self, **values: Any) -> Span:
        if self.broken:
            raise RuntimeError("langfuse down")
        return Span(self.spans, values)

    def flush(self) -> None:
        if self.broken:
            raise RuntimeError("langfuse down")
        self.flushed = True


async def test_recorder_traces_and_survives_failures() -> None:
    def broken_sessions() -> Any:
        raise ConnectionError("db down")

    sdk = Langfuse()
    recorder = DatabaseRecorder(broken_sessions, LangfuseTracer(sdk))
    record = CallRecord(None, "post", "claude", "m", "post_v1", 10, 20, 0, 5, False, "boom")  # type: ignore[arg-type]
    await recorder.record(record)  # the database failure is swallowed
    (span,) = sdk.spans
    assert span["as_type"] == "generation" and span["level"] == "ERROR"
    assert span["usage_details"] == {"input": 10, "output": 20}
    assert "input" not in span and "output" not in span  # no prompt or completion text
    recorder.close()
    assert sdk.flushed
    sdk.broken = True
    await recorder.record(record)
    recorder.close()


def test_tracer_needs_both_keys() -> None:
    assert LangfuseTracer.from_settings(make_settings()) is None
    configured = make_settings(langfuse_public_key="pk", langfuse_secret_key="sk")
    tracer = LangfuseTracer.from_settings(configured)
    assert tracer is not None
    json.dumps({"ok": True})
