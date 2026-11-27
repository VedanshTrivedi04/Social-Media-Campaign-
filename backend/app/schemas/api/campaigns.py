from __future__ import annotations

import uuid
from datetime import date, datetime, time
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.ai.chains.ai_edit import EditAction, EditField
from app.ai.chains.post import PostField
from app.models.enums import (
    CampaignStatus,
    FunnelStage,
    Language,
    Objective,
    Platform,
    PostFormat,
    PostStatus,
    StrategyAuthor,
    VersionSource,
)
from app.schemas.api.common import PatchRequest, Request, Response, ShortStr, Timestamped
from app.schemas.llm.post import CTA, Caption, CreativeBrief, VideoScript
from app.schemas.llm.strategy import CampaignStrategy


def _unique[T](values: list[T]) -> list[T]:
    return list(dict.fromkeys(values))


Platforms = Annotated[list[Platform], Field(min_length=1, max_length=8)]
Languages = Annotated[list[Language], Field(min_length=1, max_length=3)]
Budget = Annotated[int, Field(ge=0, le=1_000_000_000)]
Instructions = Annotated[str, StringConstraints(max_length=2000)]
Offer = Annotated[str, StringConstraints(max_length=500)]
PersonaIds = Annotated[list[uuid.UUID], Field(max_length=10)]


class CampaignCreate(Request):
    brand_id: uuid.UUID
    product_id: uuid.UUID | None = None
    persona_ids: PersonaIds = Field(default_factory=list)
    name: ShortStr
    objective: Objective
    start_date: date
    duration_days: Literal[15] = 15
    budget_inr: Budget
    platforms: Platforms
    languages: Languages = Field(default_factory=lambda: [Language.english])
    key_offer: Offer | None = None
    extra_instructions: Instructions | None = None

    _dedupe = field_validator("platforms", "languages", "persona_ids")(_unique)


class CampaignUpdate(PatchRequest):
    product_id: uuid.UUID | None = None
    persona_ids: PersonaIds | None = None
    name: ShortStr | None = None
    objective: Objective | None = None
    start_date: date | None = None
    budget_inr: Budget | None = None
    platforms: Platforms | None = None
    languages: Languages | None = None
    key_offer: Offer | None = None
    extra_instructions: Instructions | None = None
    status: Literal["ready", "active", "completed"] | None = None


class CampaignResponse(Timestamped):
    brand_id: uuid.UUID
    product_id: uuid.UUID | None
    persona_ids: list[uuid.UUID]
    name: str
    objective: Objective
    start_date: date
    duration_days: int
    budget_inr: int
    platforms: list[Platform]
    languages: list[Language]
    key_offer: str | None
    extra_instructions: str | None
    status: CampaignStatus


class StrategyResponse(Timestamped):
    campaign_id: uuid.UUID
    version: int
    is_current: bool
    created_by: StrategyAuthor
    data: CampaignStrategy


class StrategyUpdate(Request):
    data: CampaignStrategy


class RegenerateStrategyRequest(Request):
    instructions: Instructions | None = None


class ContentResponse(Response):
    captions: list[Caption]
    ctas: list[CTA]
    hashtags: list[str]
    creative_brief: CreativeBrief
    script: VideoScript | None
    quality_score: float | None
    score_breakdown: dict[str, Any] | None
    version: int
    updated_at: datetime


class VariantResponse(Response):
    platform: Platform
    content: dict[str, Any]
    char_count: int
    is_valid: bool
    issues: list[str]


class PostResponse(Timestamped):
    campaign_id: uuid.UUID
    day_number: int
    post_date: date
    platform: Platform
    format: PostFormat
    pillar: str
    funnel_stage: FunnelStage
    topic: str
    hook: str
    post_time: time
    status: PostStatus
    position: int
    content: ContentResponse | None
    variants: list[VariantResponse]


class CalendarResponse(BaseModel):
    campaign: CampaignResponse
    strategy: StrategyResponse | None
    posts: list[PostResponse]


class ContentPatch(Request):
    captions: Annotated[list[Caption], Field(min_length=3, max_length=3)] | None = None
    ctas: Annotated[list[CTA], Field(min_length=3, max_length=3)] | None = None
    hashtags: Annotated[list[str], Field(max_length=40)] | None = None
    creative_brief: CreativeBrief | None = None
    script: VideoScript | None = None


class PostUpdate(PatchRequest):
    topic: Annotated[str, StringConstraints(min_length=1, max_length=300)] | None = None
    hook: Annotated[str, StringConstraints(min_length=1, max_length=300)] | None = None
    day_number: Annotated[int, Field(ge=1, le=15)] | None = None
    position: Annotated[int, Field(ge=0, le=1000)] | None = None
    post_time: time | None = None
    status: PostStatus | None = None
    content: ContentPatch | None = None


class RegeneratePostRequest(Request):
    field: PostField = "all"
    instructions: Instructions | None = None


class AiEditRequest(Request):
    action: EditAction
    field: EditField
    index: Annotated[int, Field(ge=0, le=2)] | None = Field(
        None, description="Edit only this caption or CTA (0-2)"
    )
    target_language: Language | None = None
    custom_instruction: Instructions | None = None


class VariantsRequest(Request):
    platforms: Platforms

    _dedupe = field_validator("platforms")(_unique)


class VersionResponse(Response):
    id: uuid.UUID
    version: int
    source: VersionSource
    data: dict[str, Any]
    created_at: datetime


class StrategyVersionPage(BaseModel):
    items: list[StrategyResponse]
    next_cursor: str | None
