from __future__ import annotations

from pydantic import Field, field_validator

from app.models.enums import FunnelStage, Platform, PostFormat
from app.schemas.llm.base import LLMModel

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


class CalendarSlot(LLMModel):
    day_number: int = Field(ge=1, le=15)
    platform: Platform
    format: PostFormat
    pillar: str = Field(min_length=1, max_length=120)
    funnel_stage: FunnelStage
    topic: str = Field(min_length=1, max_length=300)
    hook: str = Field(min_length=1, max_length=300)
    post_time: str = Field(pattern=TIME_PATTERN, description="24-hour HH:MM, Asia/Kolkata")
    festival: str | None = None


class CalendarPlan(LLMModel):
    slots: list[CalendarSlot] = Field(min_length=1, max_length=15)

    @field_validator("slots")
    @classmethod
    def ordered(cls, slots: list[CalendarSlot]) -> list[CalendarSlot]:
        return sorted(slots, key=lambda s: (s.day_number, s.post_time))
