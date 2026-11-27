"""Claude adapter using native JSON-schema structured output.

Forced tool choice and sampling parameters are rejected by current Claude models, so the
schema goes in `output_config.format` and temperature is sent only if configuration says
the configured models accept it.
"""

from __future__ import annotations

from typing import Any

import anthropic

from app.ai.adapters.base import retryable_status
from app.ai.types import CompletionRequest, ProviderError, RawCompletion, RawEmbedding
from app.core.config import Settings

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def build_request(request: CompletionRequest, settings: Settings) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "model": request.model,
        "max_tokens": request.max_tokens,
        "system": request.system,
        "messages": [{"role": "user", "content": request.user}],
        "output_config": {
            "format": {
                "type": "json_schema",
                "schema": anthropic.transform_schema(request.schema),
            }
        },
    }
    if settings.sends_temperature("claude"):
        kwargs["temperature"] = request.temperature
    return kwargs


def extract_text(content: list[Any]) -> str:
    """Join text blocks; discard anything produced before a server-side model fallback."""
    parts: list[str] = []
    for block in content:
        if block.type == "fallback":
            parts.clear()
        elif block.type == "text":
            parts.append(block.text)
    return "".join(parts)


class ClaudeAdapter:
    def __init__(self, settings: Settings, client: Any = None) -> None:
        self.settings = settings
        # Retries are owned by LLMClient so every attempt is logged and costed.
        self.client = client or anthropic.AsyncAnthropic(
            api_key=settings.api_key_for("claude"),
            timeout=settings.llm_timeout_sec,
            max_retries=0,
        )

    async def complete(self, request: CompletionRequest) -> RawCompletion:
        kwargs = build_request(request, self.settings)
        try:
            # Streaming avoids HTTP timeouts on long outputs.
            if self.settings.claude_server_fallback and request.tier == "strong":
                manager = self.client.beta.messages.stream(
                    betas=[FALLBACK_BETA], fallbacks="default", **kwargs
                )
            else:
                manager = self.client.messages.stream(**kwargs)
            async with manager as stream:
                message = await stream.get_final_message()
        except anthropic.APIConnectionError as exc:  # includes timeouts
            raise ProviderError(f"claude connection error: {exc}", retryable=True) from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(
                f"claude HTTP {exc.status_code}", retryable=retryable_status(exc.status_code)
            ) from exc
        if message.stop_reason in ("refusal", "max_tokens"):
            raise ProviderError(f"claude stopped: {message.stop_reason}", retryable=False)
        return RawCompletion(
            text=extract_text(message.content),
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            model=message.model,
        )

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding:
        raise ProviderError("claude does not provide embeddings", retryable=False)

    async def aclose(self) -> None:
        await self.client.close()
