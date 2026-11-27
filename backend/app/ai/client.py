"""`LLMClient`: the only way application code talks to a model.

Handles provider selection, per-provider concurrency, retries with backoff and jitter,
one JSON repair attempt, provider fallback, and logging of every call.
"""

from __future__ import annotations

import asyncio
import json
import random
import time
import uuid
import weakref
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from decimal import Decimal
from typing import TypeVar, cast, get_args

import structlog
from pydantic import BaseModel, ValidationError

from app.ai.adapters.base import ProviderAdapter
from app.ai.cost import PricingTable
from app.ai.tracing import CallRecord, CallRecorder
from app.ai.types import CompletionRequest, ProviderError, RawCompletion, RenderedPrompt, Tier
from app.core.config import Provider, Settings
from app.models.brand import EMBEDDING_DIM

log = structlog.get_logger(__name__)
S = TypeVar("S", bound=BaseModel)

_semaphores: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Semaphore]]
_semaphores = weakref.WeakKeyDictionary()
EMBED_BATCH = 96


def provider_semaphore(provider: str, limit: int) -> asyncio.Semaphore:
    """Process-wide limit per provider (one registry per running event loop)."""
    registry = _semaphores.setdefault(asyncio.get_running_loop(), {})
    if provider not in registry:
        registry[provider] = asyncio.Semaphore(limit)
    return registry[provider]


class LLMError(Exception):
    """Every configured provider failed."""


class _InvalidOutput(Exception):
    def __init__(self, message: str, raw: str) -> None:
        super().__init__(message)
        self.raw = raw


def parse_output[M: BaseModel](text: str, schema: type[M]) -> M:
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        return schema.model_validate(json.loads(body))
    except json.JSONDecodeError as exc:
        raise _InvalidOutput(f"Response was not valid JSON: {exc}", text) from exc
    except ValidationError as exc:
        summary = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or '(root)'}: {e['msg']}" for e in exc.errors()
        )
        raise _InvalidOutput(summary[:2000], text) from exc


class LLMClient:
    def __init__(
        self,
        settings: Settings,
        adapters: Mapping[str, ProviderAdapter],
        recorder: CallRecorder,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self.adapters = dict(adapters)
        self.recorder = recorder
        self.pricing = PricingTable(settings.llm_pricing)
        self._sleep = sleep

    async def structured(
        self,
        prompt: RenderedPrompt,
        schema: type[S],
        tier: Tier,
        temperature: float = 0.5,
        max_tokens: int = 8000,
        step_name: str = "",
        job_id: uuid.UUID | None = None,
    ) -> S:
        step = step_name or prompt.name
        failures: list[str] = []
        for provider in self.settings.providers_in_use:
            adapter = self.adapters.get(provider)
            model = self.settings.model_for(provider, tier)
            if adapter is None or not model:
                failures.append(f"{provider}: not configured")
                continue
            request = CompletionRequest(
                model=model,
                system=prompt.system,
                user=prompt.user,
                schema=schema,
                tier=tier,
                temperature=temperature,
                max_tokens=max_tokens,
                step_name=step,
                meta=prompt.meta,
            )
            try:
                result = await self._with_repair(provider, adapter, request, prompt, job_id)
                return cast("S", result)
            except (ProviderError, _InvalidOutput) as exc:
                failures.append(f"{provider}: {exc}")
                log.warning("llm_provider_failed", provider=provider, step=step)
        raise LLMError(f"All providers failed for step '{step}': " + " | ".join(failures)[:1500])

    async def _with_repair(
        self,
        provider: Provider,
        adapter: ProviderAdapter,
        request: CompletionRequest,
        prompt: RenderedPrompt,
        job_id: uuid.UUID | None,
    ) -> BaseModel:
        try:
            return await self._attempt(provider, adapter, request, prompt.version, job_id)
        except _InvalidOutput as invalid:
            repair = replace(
                request,
                user=(
                    f"{request.user}\n\nYour previous response failed validation.\n"
                    f"Errors: {invalid}\nPrevious response:\n{invalid.raw[:6000]}\n"
                    "Return the complete corrected JSON object only."
                ),
            )
            return await self._attempt(provider, adapter, repair, prompt.version, job_id)

    async def _attempt(
        self,
        provider: Provider,
        adapter: ProviderAdapter,
        request: CompletionRequest,
        prompt_version: str,
        job_id: uuid.UUID | None,
    ) -> BaseModel:
        """One logical call: retries transport failures, then validates the output."""
        max_retries = self.settings.llm_max_retries
        for attempt in range(max_retries + 1):
            started = time.perf_counter()
            try:
                async with provider_semaphore(provider, self.settings.concurrency_for(provider)):
                    started = time.perf_counter()
                    completion = await asyncio.wait_for(
                        adapter.complete(request), timeout=self.settings.llm_timeout_sec
                    )
            except (ProviderError, TimeoutError) as exc:
                error = (
                    exc
                    if isinstance(exc, ProviderError)
                    else ProviderError("request timed out", retryable=True)
                )
                await self._record(
                    job_id, request.step_name, provider, request.model, prompt_version,
                    None, started, str(error),
                )  # fmt: skip
                if not error.retryable or attempt == max_retries:
                    raise error from exc
                await self._backoff(attempt, error.retry_after)
                continue
            try:
                result = parse_output(completion.text, request.schema)
            except _InvalidOutput as exc:
                await self._record(
                    job_id, request.step_name, provider, request.model, prompt_version,
                    completion, started, f"validation: {exc}",
                )  # fmt: skip
                raise
            await self._record(
                job_id, request.step_name, provider, request.model, prompt_version,
                completion, started, None,
            )  # fmt: skip
            return result
        raise ProviderError("retries exhausted", retryable=False)  # pragma: no cover

    async def _backoff(self, attempt: int, retry_after: float | None = None) -> None:
        base = self.settings.llm_retry_base_delay_sec * (2**attempt)
        delay = base + random.uniform(0, base / 2)  # noqa: S311
        if retry_after is not None:
            delay = max(delay, min(retry_after, self.settings.llm_max_retry_after_sec))
        await self._sleep(delay)

    async def _record(
        self,
        job_id: uuid.UUID | None,
        step: str,
        provider: str,
        model: str,
        prompt_version: str,
        completion: RawCompletion | None,
        started: float,
        error: str | None,
    ) -> None:
        used_model = (completion.model if completion else "") or model
        inputs = completion.input_tokens if completion else 0
        outputs = completion.output_tokens if completion else 0
        cost = self.pricing.cost_usd(used_model, inputs, outputs) if completion else Decimal(0)
        await self.recorder.record(
            CallRecord(
                job_id=job_id,
                step=step[:80],
                provider=provider,
                model=used_model[:100],
                prompt_version=prompt_version[:60],
                input_tokens=inputs,
                output_tokens=outputs,
                cost_usd=cost,
                latency_ms=int((time.perf_counter() - started) * 1000),
                success=error is None,
                error=self._scrub(error) if error else None,
            )
        )

    def _scrub(self, text: str) -> str:
        for provider in get_args(Provider):
            key = self.settings.api_key_for(provider)
            if key:
                text = text.replace(key, "[redacted]")
        return text[:1000]

    async def embed(
        self, texts: list[str], *, job_id: uuid.UUID | None = None
    ) -> list[list[float]]:
        """Embeddings have no cross-provider fallback: vector spaces are not compatible."""
        if not texts:
            return []
        provider = self.settings.embedding_provider
        adapter = self.adapters.get(provider)
        model = self.settings.embedding_model()
        if adapter is None or not model:
            raise LLMError(f"Embedding provider '{provider}' is not configured")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = texts[start : start + EMBED_BATCH]
            vectors.extend(await self._embed_batch(provider, adapter, model, batch, job_id))
        return vectors

    async def _embed_batch(
        self,
        provider: Provider,
        adapter: ProviderAdapter,
        model: str,
        batch: list[str],
        job_id: uuid.UUID | None,
    ) -> list[list[float]]:
        max_retries = self.settings.llm_max_retries
        for attempt in range(max_retries + 1):
            started = time.perf_counter()
            try:
                async with provider_semaphore(provider, self.settings.concurrency_for(provider)):
                    result = await adapter.embed(model, batch, EMBEDDING_DIM)
            except ProviderError as exc:
                await self._record(job_id, "embed", provider, model, "-", None, started, str(exc))
                if not exc.retryable or attempt == max_retries:
                    raise LLMError(f"Embedding failed: {exc}") from exc
                await self._backoff(attempt, exc.retry_after)
                continue
            if len(result.vectors) != len(batch) or any(
                len(v) != EMBEDDING_DIM for v in result.vectors
            ):
                raise LLMError("Embedding provider returned vectors of an unexpected shape")
            await self._record(
                job_id, "embed", provider, model, "-",
                RawCompletion("", result.input_tokens, 0, model), started, None,
            )  # fmt: skip
            return result.vectors
        raise LLMError("Embedding retries exhausted")  # pragma: no cover

    async def aclose(self) -> None:
        for adapter in self.adapters.values():
            await adapter.aclose()
        self.recorder.close()
