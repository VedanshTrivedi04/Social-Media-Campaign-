"""Adapt step: rewrite a post natively for another platform."""

from __future__ import annotations

import uuid

from app.ai.chains.post import brand_rules
from app.ai.chains.repair import validate_and_repair
from app.ai.client import LLMClient
from app.ai.rendering import render
from app.ai.validators import LIMIT_TEXT, Report, validate_variant
from app.models.enums import Platform
from app.schemas.llm.base import LLMModel
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import PostContent
from app.schemas.llm.variants import VARIANT_SCHEMAS

# These need their own structured fields even when they are the post's primary platform.
STRUCTURED_PRIMARY = (Platform.x, Platform.email, Platform.google_ads, Platform.youtube)


def variant_platforms(primary: Platform, campaign_platforms: list[Platform]) -> list[Platform]:
    return [p for p in campaign_platforms if p != primary or p in STRUCTURED_PRIMARY]


async def adapt_post(
    ctx: CampaignContext,
    topic: str,
    hook: str,
    content: PostContent,
    platform: Platform,
    llm: LLMClient,
    *,
    job_id: uuid.UUID | None = None,
) -> tuple[LLMModel, Report]:
    prompt = render(
        "adapt",
        ctx=ctx,
        platform=platform.value,
        limits=LIMIT_TEXT[platform],
        topic=topic,
        hook=hook,
        content=content.model_dump_json(include={"captions", "ctas", "hashtags"}),
        meta={"platform": platform.value, "hook": hook},
    )
    variant = await llm.structured(
        prompt,
        VARIANT_SCHEMAS[platform],
        tier="fast",
        temperature=0.5,
        max_tokens=6000,
        step_name=f"adapt_{platform.value}",
        job_id=job_id,
    )
    rules = brand_rules(ctx)
    return await validate_and_repair(
        ctx,
        llm,
        variant,
        lambda v: validate_variant(v, rules),
        platform,
        job_id=job_id,
    )
