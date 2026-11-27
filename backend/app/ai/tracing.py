"""Records every provider call to `llm_calls` and, when configured, to Langfuse.

Prompt and completion text are never sent to the tracer: they can contain customer data.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

import structlog

from app.core.config import Settings
from app.db.session import SessionFactory
from app.models import LLMCall

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class CallRecord:
    job_id: uuid.UUID | None
    step: str
    provider: str
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_ms: int
    success: bool
    error: str | None = None


class CallRecorder(Protocol):
    async def record(self, call: CallRecord) -> None: ...

    def close(self) -> None: ...


class LangfuseTracer:
    def __init__(self, client: Any) -> None:
        self.client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> LangfuseTracer | None:
        secret = settings.langfuse_secret_key.get_secret_value()
        if not (settings.langfuse_public_key and secret):
            return None
        from langfuse import Langfuse

        return cls(
            Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=secret,
                host=settings.langfuse_host,
            )
        )

    def trace(self, call: CallRecord) -> None:
        generation = self.client.start_observation(
            name=call.step,
            as_type="generation",
            model=call.model,
            version=call.prompt_version,
            level="DEFAULT" if call.success else "ERROR",
            status_message=call.error,
            metadata={
                "provider": call.provider,
                "prompt_version": call.prompt_version,
                "job_id": str(call.job_id) if call.job_id else None,
                "latency_ms": call.latency_ms,
            },
            usage_details={"input": call.input_tokens, "output": call.output_tokens},
            cost_details={"total": float(call.cost_usd)},
        )
        generation.end()

    def close(self) -> None:
        self.client.flush()


class DatabaseRecorder:
    def __init__(self, sessions: SessionFactory, tracer: LangfuseTracer | None = None) -> None:
        self.sessions = sessions
        self.tracer = tracer

    async def record(self, call: CallRecord) -> None:
        # Observability must never break generation.
        try:
            async with self.sessions() as db:
                db.add(LLMCall(**call.__dict__))
                await db.commit()
        except Exception as exc:
            log.error("llm_call_persist_failed", error_type=type(exc).__name__)
        if self.tracer:
            try:
                self.tracer.trace(call)
            except Exception as exc:
                log.warning("langfuse_trace_failed", error_type=type(exc).__name__)

    def close(self) -> None:
        if self.tracer:
            try:
                self.tracer.close()
            except Exception as exc:
                log.warning("langfuse_flush_failed", error_type=type(exc).__name__)
