"""Quality evals: run the real chains over sample brands.

    python -m evals.run                    # live models (needs keys and LLM_MODE=live)
    python -m evals.run --brands 3         # cheaper smoke run
    python -m evals.run --fake             # fixture models, checks the harness itself

Exits 1 if any step failed schema validation or the average judge score is below 7.
Exits 2 if it cannot run.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from app.ai.adapters.base import ProviderAdapter
from app.ai.chains.adapt import adapt_post, variant_platforms
from app.ai.chains.calendar import generate_calendar
from app.ai.chains.post import brand_rules, generate_post
from app.ai.chains.score import score_post
from app.ai.chains.strategy import generate_strategy
from app.ai.client import LLMClient, LLMError
from app.ai.factory import build_llm_client
from app.ai.festivals import festivals_for_campaign
from app.ai.rendering import render
from app.ai.tracing import CallRecord, LangfuseTracer
from app.ai.validators import find_banned_claims, validate_post_content, validate_variant
from app.core.config import Settings, get_settings
from app.models.enums import Language, Objective, Platform
from app.schemas.llm.context import (
    BrandContext,
    CampaignContext,
    FestivalContext,
    PersonaContext,
    ProductContext,
)
from app.schemas.llm.score import EvalJudgement

BRANDS_FILE = Path(__file__).with_name("brands.yaml")
START = date(2027, 10, 20)
MIN_VALIDITY = 100.0
MIN_JUDGE = 7.0


class MemoryRecorder:
    """Keeps call records in memory; evals need no database."""

    def __init__(self, tracer: LangfuseTracer | None = None) -> None:
        self.calls: list[CallRecord] = []
        self.tracer = tracer

    async def record(self, call: CallRecord) -> None:
        self.calls.append(call)
        if self.tracer:
            self.tracer.trace(call)

    def close(self) -> None:
        if self.tracer:
            self.tracer.close()


@dataclass
class Tally:
    steps: int = 0
    invalid: int = 0
    limit_violations: list[str] = field(default_factory=list)
    banned_claims: list[str] = field(default_factory=list)
    judge_scores: list[float] = field(default_factory=list)
    post_scores: list[int] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    async def step[T](self, label: str, work: Awaitable[T]) -> T | None:
        """A step is valid when it ends with schema-valid output."""
        self.steps += 1
        try:
            return await work
        except LLMError as exc:
            self.invalid += 1
            self.failures.append(f"{label}: {str(exc)[:200]}")
            return None

    @property
    def validity(self) -> float:
        return 100.0 * (self.steps - self.invalid) / self.steps if self.steps else 0.0

    @property
    def judge_average(self) -> float:
        scores = self.judge_scores
        return sum(scores) / len(scores) if scores else 0.0

    @property
    def passed(self) -> bool:
        return self.validity >= MIN_VALIDITY and self.judge_average >= MIN_JUDGE


def load_brands(path: Path = BRANDS_FILE) -> list[dict[str, Any]]:
    brands: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return brands


def context_for(sample: dict[str, Any]) -> CampaignContext:
    return CampaignContext(
        brand=BrandContext(
            name=sample["name"],
            industry=sample["industry"],
            description=sample["description"],
            usp=sample["usp"],
        ),
        product=ProductContext(name=sample["product"], price_inr=sample["price_inr"]),
        personas=[PersonaContext(name=sample["audience"])],
        name=f"{sample['name']} {sample['objective']}",
        objective=Objective(sample["objective"]),
        start_date=START,
        end_date=START + timedelta(days=14),
        duration_days=15,
        budget_inr=50000,
        platforms=[Platform(p) for p in sample["platforms"]],
        languages=[Language(sample["language"])],
        festivals=[
            FestivalContext(date=f.date, name=f.name, day_number=day, approximate=f.approximate)
            for day, f in festivals_for_campaign(START, 15)
        ],
    )


async def evaluate_brand(
    sample: dict[str, Any], llm: LLMClient, tally: Tally, posts_per_brand: int
) -> None:
    ctx, name = context_for(sample), sample["name"]
    strategy = await tally.step(f"{name}/strategy", generate_strategy(ctx, llm))
    if strategy is None:
        return
    slots = await tally.step(f"{name}/calendar", generate_calendar(ctx, strategy, llm))
    if slots is None:
        return
    rules = brand_rules(ctx)
    samples: list[dict[str, Any]] = []
    stride = max(1, len(slots) // max(posts_per_brand, 1))
    for slot in slots[::stride][:posts_per_brand]:
        label = f"{name}/day{slot.day_number}"
        generated = await tally.step(label, generate_post(ctx, strategy, slot, llm))
        if generated is None:
            continue
        content, _ = generated
        report = validate_post_content(content, slot.platform, rules)
        tally.limit_violations += [f"{label}: {e}" for e in report.errors if "limit" in e]
        text = " ".join(
            [c.text for c in content.captions] + [c.text for c in content.ctas] + content.hashtags
        )
        tally.banned_claims += [
            f"{label}: {claim}" for claim in find_banned_claims(text, ctx.claim_source)
        ]
        for platform in variant_platforms(slot.platform, ctx.platforms):
            adapted = await tally.step(
                f"{label}/{platform.value}",
                adapt_post(ctx, slot.topic, slot.hook, content, platform, llm),
            )
            if adapted is not None:
                final = validate_variant(adapted[0], rules)
                target = f"{label}/{platform.value}"
                tally.limit_violations += [f"{target}: {e}" for e in final.errors if "limit" in e]
                tally.banned_claims += [f"{target}: {e}" for e in final.errors if "claim" in e]
        total, _ = await score_post(ctx, llm, slot.hook, content, slot.platform, report)
        if total is not None:
            tally.post_scores.append(total)
        samples.append({"hook": slot.hook, "content": content.model_dump(mode="json")})
    prompt = render(
        "judge",
        objective=ctx.objective.value,
        brand=ctx.brand.model_dump_json(),
        output=json.dumps(
            {"strategy": strategy.model_dump(mode="json"), "posts": samples}, ensure_ascii=False
        ),
    )
    judgement = await tally.step(
        f"{name}/judge",
        llm.structured(prompt, EvalJudgement, tier="strong", temperature=0.0, step_name="judge"),
    )
    if judgement is not None:
        tally.judge_scores.append(judgement.score)


def report(tally: Tally, calls: list[CallRecord], brands: int, usd_to_inr: float) -> str:
    cost = sum((c.cost_usd for c in calls), Decimal(0))
    repairs = sum(1 for c in calls if c.error and c.error.startswith("validation"))
    lines = [
        f"Brands evaluated        : {brands}",
        f"Steps                   : {tally.steps}",
        f"Schema validity         : {tally.validity:.1f}% (required {MIN_VALIDITY:.0f}%)",
        f"Invalid first responses : {repairs} (repaired or sent to fallback)",
        f"Limit violations        : {len(tally.limit_violations)}",
        f"Banned claims           : {len(tally.banned_claims)}",
        f"Judge score average     : {tally.judge_average:.2f}/10 (required {MIN_JUDGE:.0f})",
        f"LLM calls               : {len(calls)}",
        f"Cost                    : ${cost:.4f} (₹{float(cost) * usd_to_inr:.2f})",
    ]
    for title, items in (
        ("Failures", tally.failures),
        ("Limit violations", tally.limit_violations),
        ("Banned claims", tally.banned_claims),
    ):
        if items:
            lines += [f"\n{title}:", *(f"  - {item}" for item in items[:40])]
    lines.append(f"\nResult: {'PASS' if tally.passed else 'FAIL'}")
    return "\n".join(lines)


async def run(
    settings: Settings,
    *,
    brands: int,
    posts_per_brand: int,
    adapters: dict[str, ProviderAdapter] | None = None,
) -> tuple[Tally, str]:
    recorder = MemoryRecorder(LangfuseTracer.from_settings(settings))

    def no_database() -> Any:
        raise RuntimeError("evals do not use the database")

    llm = build_llm_client(settings, no_database)
    llm.recorder = recorder
    if adapters is not None:
        llm.adapters = adapters
    samples = load_brands()[:brands]
    tally = Tally()
    try:
        for sample in samples:
            await evaluate_brand(sample, llm, tally, posts_per_brand)
    finally:
        await llm.aclose()
    return tally, report(tally, recorder.calls, len(samples), settings.usd_to_inr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brands", type=int, default=20)
    parser.add_argument("--posts-per-brand", type=int, default=3)
    parser.add_argument("--fake", action="store_true", help="use fixture models")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.fake:
        settings = settings.model_copy(update={"llm_mode": "fake", "langfuse_public_key": ""})
    else:
        provider = settings.llm_primary
        ready = (
            settings.llm_mode == "live"
            and settings.api_key_for(provider)
            and settings.model_for(provider, "strong")
            and settings.model_for(provider, "fast")
        )
        if not ready:
            print(
                f"Cannot run live evals: set LLM_MODE=live, the {provider} API key and its "
                "model names (or pass --fake).",
                file=sys.stderr,
            )
            return 2
    tally, text = asyncio.run(
        run(settings, brands=args.brands, posts_per_brand=args.posts_per_brand)
    )
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    return 0 if tally.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
