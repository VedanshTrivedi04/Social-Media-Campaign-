from __future__ import annotations

from collections.abc import Callable

from app.ai.adapters.base import ProviderAdapter
from app.ai.client import LLMClient
from app.ai.fake import FakeLLMClient
from app.ai.tracing import DatabaseRecorder, LangfuseTracer
from app.core.config import Provider, Settings
from app.db.session import SessionFactory


# Each vendor SDK is imported only when its provider is configured. Together they cost
# tens of megabytes per process, which matters on small instances.
def _claude(settings: Settings) -> ProviderAdapter:
    from app.ai.adapters.claude import ClaudeAdapter

    return ClaudeAdapter(settings)


def _openai(settings: Settings) -> ProviderAdapter:
    from app.ai.adapters.openai import OpenAIAdapter

    return OpenAIAdapter(settings)


def _gemini(settings: Settings) -> ProviderAdapter:
    from app.ai.adapters.gemini import GeminiAdapter

    return GeminiAdapter(settings)


def _groq(settings: Settings) -> ProviderAdapter:
    from app.ai.adapters.groq import GroqAdapter

    return GroqAdapter(settings)


_ADAPTERS: dict[Provider, Callable[[Settings], ProviderAdapter]] = {
    "claude": _claude,
    "openai": _openai,
    "gemini": _gemini,
    "groq": _groq,
}


def build_llm_client(settings: Settings, sessions: SessionFactory) -> LLMClient:
    recorder = DatabaseRecorder(sessions, LangfuseTracer.from_settings(settings))
    if settings.llm_mode == "fake":
        return FakeLLMClient(settings, recorder)
    wanted: set[Provider] = {*settings.providers_in_use, settings.embedding_provider}
    adapters: dict[str, ProviderAdapter] = {
        name: _ADAPTERS[name](settings) for name in wanted if settings.api_key_for(name)
    }
    return LLMClient(settings, adapters, recorder)
