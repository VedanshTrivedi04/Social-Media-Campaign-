"""Calendar step. The plan is checked in code, repaired by the model, then normalised."""

from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

from app.ai.client import LLMClient, LLMError
from app.ai.rendering import render
from app.ai.validators import find_duplicate_hooks
from app.models.enums import Platform, PostFormat
from app.schemas.llm.calendar import CalendarPlan, CalendarSlot
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.strategy import CampaignStrategy

MAX_REPAIRS = 2
PILLAR_TOLERANCE = 1.5

_F = PostFormat
ALLOWED_FORMATS: dict[Platform, tuple[PostFormat, ...]] = {
    Platform.instagram: (_F.reel, _F.carousel, _F.static, _F.story),
    Platform.facebook: (_F.static, _F.video, _F.carousel, _F.reel, _F.story),
    Platform.linkedin: (_F.static, _F.carousel, _F.video),
    Platform.x: (_F.tweet, _F.thread),
    Platform.youtube: (_F.video, _F.reel),
    Platform.whatsapp: (_F.broadcast,),
    Platform.email: (_F.email,),
    Platform.google_ads: (_F.ad,),
}


def allocate_pillars(pillars: list[dict[str, Any]], count: int) -> list[str]:
    """Largest-remainder allocation, interleaved so one pillar does not run back to back."""
    exact = [(p["name"], p["share_pct"] * count / 100) for p in pillars]
    quota = {name: int(value) for name, value in exact}
    by_remainder = sorted(exact, key=lambda e: e[1] - int(e[1]), reverse=True)
    for name, _ in by_remainder[: count - sum(quota.values())]:
        quota[name] += 1
    ordered: list[str] = []
    while len(ordered) < count:
        for name in quota:
            if quota[name] > 0:
                ordered.append(name)
                quota[name] -= 1
    return ordered


def check_calendar(
    slots: list[CalendarSlot], ctx: CampaignContext, strategy: CampaignStrategy
) -> list[str]:
    problems: list[str] = []
    days = ctx.duration_days
    if len(slots) != days:
        problems.append(f"expected exactly {days} slots, got {len(slots)}")
    missing = sorted(set(range(1, days + 1)) - {s.day_number for s in slots})
    if missing:
        problems.append(f"no post for day(s) {missing}")
    if outside := sorted({s.day_number for s in slots if s.day_number > days}):
        problems.append(f"day numbers outside the campaign: {outside}")
    if duplicates := find_duplicate_hooks(s.hook for s in slots):
        problems.append(f"duplicate hooks: {duplicates}")
    allowed = set(ctx.platforms)
    for slot in slots:
        if slot.platform not in allowed:
            problems.append(f"day {slot.day_number} uses a platform not in the campaign")
        elif slot.format not in ALLOWED_FORMATS[slot.platform]:
            problems.append(
                f"day {slot.day_number}: format {slot.format.value} does not suit "
                f"{slot.platform.value}"
            )
    counts = Counter(s.pillar.casefold() for s in slots)
    known = {p.name.casefold() for p in strategy.pillars}
    if unknown := sorted(set(counts) - known):
        problems.append(f"unknown pillar names: {unknown}")
    for pillar in strategy.pillars:
        expected = pillar.share_pct * len(slots) / 100
        actual = counts[pillar.name.casefold()]
        if abs(actual - expected) > PILLAR_TOLERANCE:
            problems.append(
                f"pillar '{pillar.name}' has {actual} posts; its share needs about "
                f"{round(expected)}"
            )
    return problems


def normalise_calendar(
    slots: list[CalendarSlot], ctx: CampaignContext, strategy: CampaignStrategy
) -> list[CalendarSlot]:
    """Fix everything that can be fixed deterministically (not days or hooks)."""
    names = {p.name.casefold(): p.name for p in strategy.pillars}
    counts = Counter(s.pillar.casefold() for s in slots)
    pillars_ok = set(counts) <= set(names) and all(
        abs(counts[p.name.casefold()] - p.share_pct * len(slots) / 100) <= PILLAR_TOLERANCE
        for p in strategy.pillars
    )
    allocation = allocate_pillars([p.model_dump() for p in strategy.pillars], len(slots))
    festival_days: dict[int, set[str]] = {}
    for festival in ctx.festivals:
        festival_days.setdefault(festival.day_number, set()).add(festival.name)
    result: list[CalendarSlot] = []
    for index, slot in enumerate(slots):
        platform = slot.platform
        if platform not in ctx.platforms:
            platform = ctx.platforms[index % len(ctx.platforms)]
        allowed = ALLOWED_FORMATS[platform]
        on_day = festival_days.get(slot.day_number, set())
        result.append(
            slot.model_copy(
                update={
                    "platform": platform,
                    "format": slot.format if slot.format in allowed else allowed[0],
                    "pillar": names[slot.pillar.casefold()] if pillars_ok else allocation[index],
                    "festival": slot.festival if slot.festival in on_day else None,
                }
            )
        )
    return result


async def generate_calendar(
    ctx: CampaignContext,
    strategy: CampaignStrategy,
    llm: LLMClient,
    *,
    job_id: uuid.UUID | None = None,
) -> list[CalendarSlot]:
    problems: list[str] = []
    plan = CalendarPlan.model_construct(slots=[])
    for _ in range(MAX_REPAIRS + 1):
        prompt = render(
            "calendar",
            ctx=ctx,
            strategy=strategy.model_dump_json(),
            problems=problems,
            meta={
                "platforms": [p.value for p in ctx.platforms],
                "pillars": [p.model_dump() for p in strategy.pillars],
                "duration_days": ctx.duration_days,
                "festivals": {str(f.day_number): f.name for f in ctx.festivals},
            },
        )
        plan = await llm.structured(
            prompt,
            CalendarPlan,
            tier="fast",
            temperature=0.5,
            max_tokens=8000,
            step_name="calendar",
            job_id=job_id,
        )
        problems = check_calendar(plan.slots, ctx, strategy)
        if not problems:
            break
    slots = normalise_calendar(plan.slots, ctx, strategy)
    structural = [
        p
        for p in check_calendar(slots, ctx, strategy)
        if p.startswith(("expected", "no post", "day numbers", "duplicate"))
    ]
    if structural:
        raise LLMError("The content calendar stayed invalid after repair: " + "; ".join(structural))
    return slots
