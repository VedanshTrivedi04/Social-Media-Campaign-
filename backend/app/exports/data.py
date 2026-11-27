"""The flat, ORM-free view of a campaign that every exporter consumes."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, time
from typing import Any

from app.schemas.llm.strategy import CampaignStrategy

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class ExportPost:
    post_id: uuid.UUID
    day: int
    date: date
    time: time
    platform: str
    format: str
    pillar: str
    stage: str
    topic: str
    hook: str
    status: str
    score: float | None = None
    captions: list[dict[str, Any]] = field(default_factory=list)
    ctas: list[dict[str, Any]] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    creative_brief: dict[str, Any] | None = None
    script: dict[str, Any] | None = None

    @property
    def caption(self) -> str:
        """The medium caption, which is the default one to publish."""
        for caption in self.captions:
            if caption.get("style") == "medium":
                return str(caption.get("text", ""))
        return str(self.captions[0].get("text", "")) if self.captions else ""

    @property
    def cta(self) -> str:
        return str(self.ctas[0].get("text", "")) if self.ctas else ""


@dataclass(frozen=True)
class ExportData:
    campaign_name: str
    brand_name: str
    objective: str
    start_date: date
    end_date: date
    budget_inr: int
    platforms: list[str]
    colors: list[str]
    strategy: CampaignStrategy | None
    posts: list[ExportPost]


COLUMNS = (
    "day", "date", "time", "platform", "format", "pillar", "stage", "topic", "hook",
    "caption", "CTA", "hashtags", "status", "score",
)  # fmt: skip


def row_values(post: ExportPost) -> list[str | int | float]:
    return [
        post.day,
        post.date.isoformat(),
        post.time.strftime("%H:%M"),
        post.platform,
        post.format,
        post.pillar,
        post.stage,
        post.topic,
        post.hook,
        post.caption,
        post.cta,
        " ".join(post.hashtags),
        post.status,
        post.score if post.score is not None else "",
    ]


def clean_text(value: str) -> str:
    return _CONTROL.sub("", value)


def looks_like_formula(value: str) -> bool:
    return value.startswith(_FORMULA_PREFIXES)


def safe_filename(name: str, extension: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")[:60] or "campaign"
    return f"{stem}.{extension}"
