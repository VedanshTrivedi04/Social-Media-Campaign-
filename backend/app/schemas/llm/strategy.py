from __future__ import annotations

from pydantic import Field, model_validator

from app.models.enums import FunnelStage
from app.schemas.llm.base import LLMModel


class PersonaMessage(LLMModel):
    persona: str
    key_message: str


class Pillar(LLMModel):
    name: str = Field(min_length=1, max_length=120)
    description: str
    share_pct: int = Field(ge=1, le=100)


class FunnelPhase(LLMModel):
    stage: FunnelStage
    days: str = Field(description='Day range such as "1-5"')
    goal: str
    tactics: list[str]


class PlatformMix(LLMModel):
    platform: str
    role: str
    posts_count: int = Field(ge=0)
    budget_pct: float = Field(ge=0, le=100)


class KPI(LLMModel):
    metric: str
    target: str
    unit: str


class HashtagStrategy(LLMModel):
    branded: list[str]
    niche: list[str]
    broad: list[str]


class CampaignStrategy(LLMModel):
    campaign_name: str
    big_idea: str
    tagline: str
    positioning: str
    personas_messages: list[PersonaMessage]
    pillars: list[Pillar] = Field(min_length=2, max_length=6)
    funnel_phases: list[FunnelPhase] = Field(min_length=1)
    platform_mix: list[PlatformMix] = Field(min_length=1)
    kpis: list[KPI] = Field(min_length=1)
    hashtag_strategy: HashtagStrategy
    posting_frequency: str
    risks: list[str]
    assumptions: list[str]

    @model_validator(mode="after")
    def check_pillars(self) -> CampaignStrategy:
        total = sum(p.share_pct for p in self.pillars)
        if total != 100:
            raise ValueError(f"pillar share_pct values must sum to 100, got {total}")
        names = [p.name.casefold() for p in self.pillars]
        if len(set(names)) != len(names):
            raise ValueError("pillar names must be unique")
        return self
