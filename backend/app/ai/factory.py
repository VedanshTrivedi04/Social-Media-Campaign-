from __future__ import annotations

from collections.abc import Callable

from app.ai.adapters.base import ProviderAdapter
from app.ai.adapters.claude import ClaudeAdapter
from app.ai.adapters.gemini import GeminiAdapter
from app.ai.adapters.groq import GroqAdapter
from app.ai.adapters.openai import OpenAIAdapter
from app.ai.client import LLMClient
from app.ai.fake import FakeLLMClient
from app.ai.tracing import DatabaseRecorder, LangfuseTracer
from app.core.config import Provider, Settings
from app.db.session import SessionFactory

_ADAPTERS: dict[Provider, Callable[[Settings], ProviderAdapter]] = {
    "claude": ClaudeAdapter,
    "openai": OpenAIAdapter,
    "gemini": GeminiAdapter,
    "groq": GroqAdapter,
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
