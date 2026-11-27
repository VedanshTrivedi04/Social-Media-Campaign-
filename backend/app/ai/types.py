from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

Tier = Literal["strong", "fast"]


@dataclass(frozen=True)
class RenderedPrompt:
    name: str  # e.g. "strategy"
    version: str  # e.g. "strategy_v1"
    system: str
    user: str
    # Structured facts about the request. Never sent to a provider; the fake adapter reads it.
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CompletionRequest:
    model: str
    system: str
    user: str
    schema: type[BaseModel]
    tier: Tier
    temperature: float
    max_tokens: int
    step_name: str
    meta: dict[str, Any]


@dataclass(frozen=True)
class RawCompletion:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


@dataclass(frozen=True)
class RawEmbedding:
    vectors: list[list[float]]
    input_tokens: int = 0


class ProviderError(Exception):
    def __init__(self, message: str, *, retryable: bool, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after  # seconds, when the provider says how long to wait
