"""One schema per platform, each with that platform's own fields."""

from __future__ import annotations

from pydantic import Field

from app.models.enums import Platform
from app.schemas.llm.base import LLMModel


class InstagramVariant(LLMModel):
    caption: str = Field(min_length=1)
    hashtags: list[str]


class FacebookVariant(LLMModel):
    text: str = Field(min_length=1)
    link_headline: str


class LinkedInVariant(LLMModel):
    text: str = Field(min_length=1)
    hashtags: list[str]


class XVariant(LLMModel):
    tweets: list[str] = Field(min_length=1, max_length=12)


class YouTubeVariant(LLMModel):
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    tags: list[str]


class WhatsAppVariant(LLMModel):
    message: str = Field(min_length=1)
    button_text: str


class EmailVariant(LLMModel):
    subject: list[str] = Field(min_length=2, max_length=2)
    preview_text: str
    body: str = Field(min_length=1)


class GoogleAdsVariant(LLMModel):
    headlines: list[str] = Field(min_length=1, max_length=15)
    descriptions: list[str] = Field(min_length=1, max_length=4)


VARIANT_SCHEMAS: dict[Platform, type[LLMModel]] = {
    Platform.instagram: InstagramVariant,
    Platform.facebook: FacebookVariant,
    Platform.linkedin: LinkedInVariant,
    Platform.x: XVariant,
    Platform.youtube: YouTubeVariant,
    Platform.whatsapp: WhatsAppVariant,
    Platform.email: EmailVariant,
    Platform.google_ads: GoogleAdsVariant,
}
