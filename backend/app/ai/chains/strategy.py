from __future__ import annotations

import uuid

from app.ai.client import LLMClient
from app.ai.rendering import render
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.strategy import CampaignStrategy


async def generate_strategy(
    ctx: CampaignContext,
    llm: LLMClient,
    *,
    instructions: str | None = None,
    current: CampaignStrategy | None = None,
    job_id: uuid.UUID | None = None,
) -> CampaignStrategy:
    prompt = render(
        "strategy",
        ctx=ctx,
        instructions=instructions or "",
        current=current.model_dump_json() if current else "",
        meta={
            "platforms": [p.value for p in ctx.platforms],
            "brand": ctx.brand.name,
            "instructions": instructions,
        },
    )
    strategy = await llm.structured(
        prompt,
        CampaignStrategy,
        tier="strong",
        temperature=0.3,
        max_tokens=12000,
        step_name="strategy",
        job_id=job_id,
    )
    allowed = {p.value for p in ctx.platforms}
    mix = [m for m in strategy.platform_mix if m.platform.lower() in allowed]
    return strategy.model_copy(update={"platform_mix": mix}) if mix else strategy
