"""OpenAI adapter using `response_format: json_schema`."""

from __future__ import annotations

from typing import Any

import openai

from app.ai.adapters.base import retryable_status
from app.ai.types import CompletionRequest, ProviderError, RawCompletion, RawEmbedding
from app.core.config import Provider, Settings


def _retry_after(exc: openai.APIError) -> float | None:
    response = getattr(exc, "response", None)
    try:
        return float(response.headers["retry-after"]) if response is not None else None
    except (KeyError, ValueError):
        return None


class OpenAIAdapter:
    provider: Provider = "openai"

    def __init__(self, settings: Settings, client: Any = None) -> None:
        self.settings = settings
        self.client = client or openai.AsyncOpenAI(
            api_key=settings.api_key_for("openai"),
            timeout=settings.llm_timeout_sec,
            max_retries=0,
        )

    def build_request(self, request: CompletionRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "max_completion_tokens": request.max_tokens,
            # Non-strict: optional fields are allowed; the result is re-validated in code.
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema.__name__,
                    "schema": request.schema.model_json_schema(),
                    "strict": False,
                },
            },
        }
        if self.settings.sends_temperature(self.provider):
            kwargs["temperature"] = request.temperature
        return kwargs

    def translate(self, exc: openai.APIError) -> ProviderError:
        if isinstance(exc, openai.APIConnectionError):
            return ProviderError(f"{self.provider} connection error", retryable=True)
        status = getattr(exc, "status_code", None)
        return ProviderError(
            f"{self.provider} HTTP {status}",
            retryable=retryable_status(status),
            retry_after=_retry_after(exc),
        )

    async def complete(self, request: CompletionRequest) -> RawCompletion:
        try:
            response = await self.client.chat.completions.create(**self.build_request(request))
        except openai.APIError as exc:
            raise self.translate(exc) from exc
        choice = response.choices[0]
        if choice.finish_reason in ("length", "content_filter") or not choice.message.content:
            raise ProviderError(f"{self.provider} stopped: {choice.finish_reason}", retryable=False)
        usage = response.usage
        return RawCompletion(
            text=choice.message.content,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            model=response.model,
        )

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding:
        try:
            response = await self.client.embeddings.create(
                model=model, input=texts, dimensions=dimensions
            )
        except openai.APIError as exc:
            raise self.translate(exc) from exc
        return RawEmbedding(
            [item.embedding for item in response.data], response.usage.prompt_tokens
        )

    async def aclose(self) -> None:
        await self.client.close()
