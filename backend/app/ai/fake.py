"""Fixture-backed provider used by the tests and by `LLM_MODE=fake` (never in production).

`FakeLLMClient` is a real `LLMClient` with a fake provider underneath, so retries,
validation, fallback and call logging behave exactly as they do live.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.ai.chains.calendar import allocate_pillars
from app.ai.client import LLMClient
from app.ai.tracing import CallRecorder
from app.ai.types import CompletionRequest, ProviderError, RawCompletion, RawEmbedding
from app.core.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"

# A hook may return raw response text or an exception; None falls through to the fixture.
Hook = Callable[[CompletionRequest], "str | Exception | None"]

FORMAT_BY_PLATFORM = {
    "instagram": ["reel", "carousel", "static", "story"],
    "facebook": ["static", "video", "carousel"],
    "linkedin": ["carousel", "static"],
    "x": ["tweet", "thread"],
    "youtube": ["video"],
    "whatsapp": ["broadcast"],
    "email": ["email"],
    "google_ads": ["ad"],
}


@lru_cache
def _load(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def fixture(name: str) -> Any:
    return copy.deepcopy(_load(name))


def _calendar(meta: dict[str, Any]) -> dict[str, Any]:
    topics = fixture("calendar_topics")
    duration = meta.get("duration_days", 15)
    platforms = meta.get("platforms") or ["instagram"]
    pillars = allocate_pillars(meta.get("pillars") or fixture("strategy")["pillars"], duration)
    stages = ["awareness", "consideration", "conversion", "retention"]
    slots = []
    for index in range(duration):
        platform = platforms[index % len(platforms)]
        formats = FORMAT_BY_PLATFORM[platform]
        topic = topics[index % len(topics)]
        slots.append(
            {
                "day_number": index + 1,
                "platform": platform,
                "format": formats[(index // len(platforms)) % len(formats)],
                "pillar": pillars[index],
                "funnel_stage": stages[min(index * 4 // duration, 3)],
                "topic": topic["topic"],
                "hook": topic["hook"],
                "post_time": topic["post_time"],
                "festival": (meta.get("festivals") or {}).get(str(index + 1)),
            }
        )
    return {"slots": slots}


def _strategy(meta: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = fixture("strategy")
    platforms = meta.get("platforms") or ["instagram"]
    data["platform_mix"] = [
        {
            "platform": platform,
            "role": "Primary reach and engagement",
            "posts_count": 15 // len(platforms),
            "budget_pct": round(100 / len(platforms), 1),
        }
        for platform in platforms
    ]
    if brand := meta.get("brand"):
        data["campaign_name"] = f"{brand}: {data['campaign_name']}"[:150]
    if note := meta.get("instructions"):
        data["assumptions"] = [*data["assumptions"], f"Revised per request: {note}"[:300]]
    return data


def _post(meta: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = fixture("post_content")
    if hook := meta.get("hook"):
        data["captions"][0]["text"] = f"{hook} Tap to see why."[:200]
    if instructions := meta.get("instructions"):
        data["captions"][1]["text"] = f"{data['captions'][1]['text']} ({instructions})"[:250]
    if meta.get("format") not in ("reel", "video"):
        data["script"] = None
    return data


def _edit(meta: dict[str, Any]) -> str:
    original = str(meta.get("original", ""))
    action = meta.get("action", "")
    if action == "shorter":
        words = original.split()
        return " ".join(words[: max(3, len(words) // 2)])
    if action == "translate":
        return f"[{meta.get('target_language', 'hindi')}] {original}"
    return f"{original} ({action or 'edited'})"


def render_fixture(request: CompletionRequest) -> dict[str, Any]:
    name = request.schema.__name__
    meta = request.meta
    if name == "CampaignStrategy":
        return _strategy(meta)
    if name == "CalendarPlan":
        return _calendar(meta)
    if name == "PostContent":
        return _post(meta)
    if name in ("CaptionsOnly", "CtasOnly", "HashtagsOnly", "BriefOnly", "ScriptOnly"):
        post = _post({**meta, "format": "reel"})
        key = {
            "CaptionsOnly": "captions",
            "CtasOnly": "ctas",
            "HashtagsOnly": "hashtags",
            "BriefOnly": "creative_brief",
            "ScriptOnly": "script",
        }[name]
        if key == "captions":
            post["captions"][2]["text"] = "A fresh take. " + post["captions"][2]["text"]
        return {key: post[key]}
    if name == "EditedText":
        return {"text": _edit(meta)}
    if name.endswith("Variant"):
        variants: dict[str, dict[str, Any]] = fixture("variants")
        return variants[name]
    simple = {
        "QualityScore": "score",
        "BrandAutofill": "autofill",
        "EvalJudgement": "judgement",
    }
    data: dict[str, Any] = fixture(simple[name])
    return data


def fake_vector(text: str, dimensions: int) -> list[float]:
    """Deterministic unit vector; texts that share words end up closer together."""
    vector = [0.0] * dimensions
    for word in text.lower().split():
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % dimensions] += 1.0
    if not any(vector):
        vector[0] = 1.0
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector]


class FakeAdapter:
    def __init__(self, hook: Hook | None = None) -> None:
        self.hook = hook
        self.requests: list[CompletionRequest] = []

    async def complete(self, request: CompletionRequest) -> RawCompletion:
        self.requests.append(request)
        override = self.hook(request) if self.hook else None
        if isinstance(override, Exception):
            raise override
        text = override if override is not None else json.dumps(render_fixture(request))
        return RawCompletion(
            text=text,
            input_tokens=(len(request.system) + len(request.user)) // 4,
            output_tokens=len(text) // 4,
            model=request.model,
        )

    async def embed(self, model: str, texts: list[str], dimensions: int) -> RawEmbedding:
        if not texts:
            raise ProviderError("nothing to embed", retryable=False)
        return RawEmbedding(
            [fake_vector(t, dimensions) for t in texts], sum(len(t) // 4 for t in texts)
        )

    async def aclose(self) -> None:
        return None


async def _no_sleep(_: float) -> None:
    return None


class FakeLLMClient(LLMClient):
    def __init__(self, settings: Settings, recorder: CallRecorder) -> None:
        self.fakes = {name: FakeAdapter() for name in ("claude", "openai", "gemini", "groq")}
        super().__init__(settings, self.fakes, recorder, sleep=_no_sleep)

    def set_hook(self, provider: str, hook: Hook | None) -> None:
        self.fakes[provider].hook = hook

    @property
    def requests(self) -> list[CompletionRequest]:
        return [r for adapter in self.fakes.values() for r in adapter.requests]
