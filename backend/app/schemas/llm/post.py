from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from app.schemas.llm.base import LLMModel

CaptionStyle = Literal["short", "medium", "story"]


class Caption(LLMModel):
    style: CaptionStyle
    text: str = Field(min_length=1)


class CTA(LLMModel):
    text: str = Field(min_length=1)
    type: str = Field(description="For example: shop, learn_more, comment, share, signup, dm")


class CreativeBrief(LLMModel):
    concept: str
    layout: str
    colors: list[str]
    text_on_image: str
    visual_references: list[str]


class Scene(LLMModel):
    shot: str
    visual: str
    voiceover: str
    on_screen_text: str


class VideoScript(LLMModel):
    duration_sec: int = Field(ge=5, le=600)
    scenes: list[Scene] = Field(min_length=1, max_length=20)


def _three_styles(captions: list[Caption]) -> list[Caption]:
    if sorted(c.style for c in captions) != ["medium", "short", "story"]:
        raise ValueError("captions must contain exactly one each of short, medium and story")
    return captions


class PostContent(LLMModel):
    captions: list[Caption] = Field(min_length=3, max_length=3)
    ctas: list[CTA] = Field(min_length=3, max_length=3)
    hashtags: list[str] = Field(max_length=40)
    creative_brief: CreativeBrief
    script: VideoScript | None = None

    _check_styles = field_validator("captions")(_three_styles)


# Partial schemas for single-field regeneration and AI edits.


class CaptionsOnly(LLMModel):
    captions: list[Caption] = Field(min_length=3, max_length=3)

    _check_styles = field_validator("captions")(_three_styles)


class CtasOnly(LLMModel):
    ctas: list[CTA] = Field(min_length=3, max_length=3)


class HashtagsOnly(LLMModel):
    hashtags: list[str] = Field(min_length=1, max_length=40)


class BriefOnly(LLMModel):
    creative_brief: CreativeBrief


class ScriptOnly(LLMModel):
    script: VideoScript


class EditedText(LLMModel):
    text: str = Field(min_length=1)
