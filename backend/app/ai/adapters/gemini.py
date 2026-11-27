"""Google GenAI adapter using `response_json_schema`."""

from __future__ import annotations

from typing import Any, cast

import httpx
from google import genai
from google.genai import errors, types

from app.ai.adapters.base import retryable_status
from app.ai.types import CompletionRequest, ProviderError, RawCompletion, RawEmbedding
from app.core.config import Settings


def _translate(exc: Exception) -> ProviderError:
    if isinstance(exc, errors.APIError):
        return ProviderError(f"gemini HTTP {exc.code}", retryable=retryable_status(exc.code))
    return ProviderError("gemini connection error", retryable=True)


class GeminiAdapter:
    def __init__(self, settings: Settings, client: Any = None) -> None:
        self.settings = settings
        self.client = client or genai.Client(
            api_key=settings.api_key_for("gemini"),
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_sec * 1000)),
        )

    async def complete(self, request: CompletionRequest) -> RawCompletion:
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            response_mime_type="application/json",
            response_json_schema=request.schema.model_json_schema(),
            max_output_tokens=request.max_tokens,
            temperature=request.temperature if self.settings.sends_temperature("gemini") else None,
        )
        try:
            response = await self.client.aio.models.generate_content(
                model=request.model, contents=request.user, config=config
            )
        except (errors.APIError, httpx.HTTPError, TimeoutError) as exc:
            raise _translate(exc) from exc
        if not response.text:
            raise ProviderError("gemini returned no text", retryable=False)
        usage = response.usage_metadata
        output = 0
        if usage:
            output = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        return RawCompletion(
            text=response.text,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=output,
            model=request.model,
        )

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding:
        try:
            response = await self.client.aio.models.embed_content(
                model=model,
                contents=cast("Any", texts),
                config=types.EmbedContentConfig(output_dimensionality=dimensions),
            )
        except (errors.APIError, httpx.HTTPError, TimeoutError) as exc:
            raise _translate(exc) from exc
        vectors = [list(e.values or []) for e in response.embeddings or []]
        # The API does not report embedding token usage; estimate for cost tracking.
        return RawEmbedding(vectors, sum(len(t) // 4 for t in texts))

    async def aclose(self) -> None:
        return None
