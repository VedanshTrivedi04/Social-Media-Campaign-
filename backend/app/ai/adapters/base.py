from __future__ import annotations

from typing import Protocol

from app.ai.types import CompletionRequest, RawCompletion, RawEmbedding


class ProviderAdapter(Protocol):
    """One provider. Implementations translate SDK exceptions into `ProviderError`."""

    async def complete(self, request: CompletionRequest) -> RawCompletion: ...

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding: ...

    async def aclose(self) -> None: ...


def retryable_status(status: int | None) -> bool:
    return status is not None and (status in (408, 409, 429) or status >= 500)
