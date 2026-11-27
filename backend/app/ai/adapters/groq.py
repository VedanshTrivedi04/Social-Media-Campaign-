"""Groq adapter. Groq serves an OpenAI-compatible API, so only the differences live here."""

from __future__ import annotations

import json
from typing import Any

import openai

from app.ai.adapters.openai import OpenAIAdapter
from app.ai.types import CompletionRequest, ProviderError, RawEmbedding
from app.core.config import Provider, Settings


class GroqAdapter(OpenAIAdapter):
    provider: Provider = "groq"

    def __init__(self, settings: Settings, client: Any = None) -> None:
        super().__init__(
            settings,
            client
            or openai.AsyncOpenAI(
                api_key=settings.api_key_for("groq"),
                base_url=settings.groq_base_url,
                timeout=settings.llm_timeout_sec,
                max_retries=0,
            ),
        )

    def build_request(self, request: CompletionRequest) -> dict[str, Any]:
        kwargs = super().build_request(request)
        kwargs["max_completion_tokens"] = min(
            request.max_tokens, self.settings.groq_max_output_tokens
        )
        if self.settings.groq_structured_mode == "json_object":
            # This mode only guarantees JSON, so the schema has to travel in the prompt.
            # The word "JSON" must appear in the messages.
            schema = json.dumps(request.schema.model_json_schema(), separators=(",", ":"))
            kwargs["messages"][0]["content"] += f"\n\nJSON Schema for your reply:\n{schema}"
            kwargs["response_format"] = {"type": "json_object"}
        if self.settings.groq_reasoning_effort:
            kwargs["reasoning_effort"] = self.settings.groq_reasoning_effort
        return kwargs

    def translate(self, exc: openai.APIError) -> ProviderError:
        # Groq answers 400 when the model's output fails its JSON check; a retry can succeed.
        if getattr(exc, "code", None) == "json_validate_failed":
            return ProviderError("groq could not produce valid JSON", retryable=True)
        return super().translate(exc)

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding:
        raise ProviderError("groq does not provide embeddings", retryable=False)
