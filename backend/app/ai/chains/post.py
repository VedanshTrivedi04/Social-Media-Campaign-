"""Post step: write one calendar slot, or rewrite one field of it."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from app.ai.chains.repair import validate_and_repair
from app.ai.client import LLMClient
from app.ai.rendering import render
from app.ai.validators import LIMIT_TEXT, BrandRules, Report, validate_post_content
from app.models.enums import PostFormat
from app.schemas.llm.base import LLMModel
from app.schemas.llm.calendar import CalendarSlot
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import (
    BriefOnly,
    CaptionsOnly,
    CtasOnly,
    HashtagsOnly,
    PostContent,
    ScriptOnly,
)
from app.schemas.llm.strategy import CampaignStrategy

PostField = Literal["captions", "ctas", "hashtags", "brief", "script", "all"]
SCRIPT_FORMATS = (PostFormat.reel, PostFormat.video)

FIELD_SCHEMAS: dict[str, tuple[type[LLMModel], str]] = {
    "captions": (CaptionsOnly, "captions"),
    "ctas": (CtasOnly, "ctas"),
    "hashtags": (HashtagsOnly, "hashtags"),
    "brief": (BriefOnly, "creative_brief"),
    "script": (ScriptOnly, "script"),
}


def brand_rules(ctx: CampaignContext) -> BrandRules:
    return BrandRules(tuple(ctx.brand.dont_words), ctx.claim_source)


def strategy_summary(strategy: CampaignStrategy | None) -> str:
    if strategy is None:
        return ""
    messages = "; ".join(f"{m.persona}: {m.key_message}" for m in strategy.personas_messages)
    return (
        f"Big idea: {strategy.big_idea}\nTagline: {strategy.tagline}\n"
        f"Positioning: {strategy.positioning}\nKey messages: {messages}\n"
        f"Branded hashtags: {' '.join(strategy.hashtag_strategy.branded)}"
    )


def _normalise_hashtags(tags: list[str]) -> list[str]:
    cleaned = ("#" + "".join(t.lstrip("#").split()) for t in tags if t.strip("# "))
    return list(dict.fromkeys(cleaned))


def _prompt_args(
    ctx: CampaignContext,
    strategy: CampaignStrategy | None,
    slot: CalendarSlot,
    instructions: str | None,
) -> dict[str, Any]:
    return {
        "ctx": ctx,
        "slot": {
            "day_number": slot.day_number,
            "platform": slot.platform.value,
            "format": slot.format.value,
            "funnel_stage": slot.funnel_stage.value,
            "festival": slot.festival,
            "pillar": slot.pillar,
            "topic": slot.topic,
            "hook": slot.hook,
        },
        "strategy_summary": strategy_summary(strategy),
        "limits": LIMIT_TEXT[slot.platform],
        "instructions": instructions or "",
        "meta": {
            "day_number": slot.day_number,
            "hook": slot.hook,
            "platform": slot.platform.value,
            "format": slot.format.value,
            "instructions": instructions,
        },
    }


async def _write_script(
    ctx: CampaignContext,
    llm: LLMClient,
    strategy: CampaignStrategy | None,
    slot: CalendarSlot,
    content: PostContent,
    job_id: uuid.UUID | None,
) -> PostContent:
    prompt = render(
        "post",
        field="script",
        current=content.model_dump_json(),
        **_prompt_args(ctx, strategy, slot, None),
    )
    result = await llm.structured(
        prompt, ScriptOnly, tier="strong", max_tokens=8000, step_name="post_script", job_id=job_id
    )
    return content.model_copy(update={"script": result.script})


async def finalise_content(
    ctx: CampaignContext,
    llm: LLMClient,
    strategy: CampaignStrategy | None,
    slot: CalendarSlot,
    content: PostContent,
    job_id: uuid.UUID | None = None,
) -> tuple[PostContent, Report]:
    """Enforce the script rule, tidy hashtags, then validate and repair."""
    needs_script = slot.format in SCRIPT_FORMATS
    if needs_script and content.script is None:
        content = await _write_script(ctx, llm, strategy, slot, content, job_id)

    def tidy(value: PostContent) -> PostContent:
        update: dict[str, Any] = {"hashtags": _normalise_hashtags(value.hashtags)}
        if not needs_script:
            update["script"] = None
        return value.model_copy(update=update)

    rules = brand_rules(ctx)
    content, report = await validate_and_repair(
        ctx,
        llm,
        tidy(content),
        lambda c: validate_post_content(tidy(c), slot.platform, rules),
        slot.platform,
        job_id=job_id,
    )
    return tidy(content), report


async def generate_post(
    ctx: CampaignContext,
    strategy: CampaignStrategy | None,
    slot: CalendarSlot,
    llm: LLMClient,
    *,
    instructions: str | None = None,
    current: PostContent | None = None,
    job_id: uuid.UUID | None = None,
) -> tuple[PostContent, Report]:
    prompt = render(
        "post",
        field="",
        current=current.model_dump_json() if current else "",
        **_prompt_args(ctx, strategy, slot, instructions),
    )
    content = await llm.structured(
        prompt,
        PostContent,
        tier="strong",
        temperature=0.7,
        max_tokens=10000,
        step_name="post",
        job_id=job_id,
    )
    return await finalise_content(ctx, llm, strategy, slot, content, job_id)


async def regenerate_field(
    ctx: CampaignContext,
    strategy: CampaignStrategy | None,
    slot: CalendarSlot,
    llm: LLMClient,
    current: PostContent,
    field: str,
    *,
    instructions: str | None = None,
    job_id: uuid.UUID | None = None,
) -> tuple[PostContent, Report]:
    """Replace exactly one field; every other field is carried over unchanged."""
    schema, attribute = FIELD_SCHEMAS[field]
    prompt = render(
        "post",
        field=field,
        current=current.model_dump_json(),
        **_prompt_args(ctx, strategy, slot, instructions),
    )
    part = await llm.structured(
        prompt,
        schema,
        tier="strong",
        temperature=0.8,
        max_tokens=8000,
        step_name=f"post_{field}",
        job_id=job_id,
    )
    updated = current.model_copy(update={attribute: getattr(part, attribute)})
    if attribute == "hashtags":
        updated = updated.model_copy(update={"hashtags": _normalise_hashtags(updated.hashtags)})
    return updated, validate_post_content(updated, slot.platform, brand_rules(ctx))
