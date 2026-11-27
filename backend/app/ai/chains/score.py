"""Score step: a fast LLM judge, bounded by deterministic rules."""

from __future__ import annotations

import uuid
from typing import Any

from app.ai.client import LLMClient, LLMError
from app.ai.rendering import render
from app.ai.validators import Report
from app.models.enums import Platform
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import PostContent
from app.schemas.llm.score import QualityScore

WEIGHTS = {
    "hook": 0.25,
    "readability": 0.20,
    "cta_clarity": 0.20,
    "brand_fit": 0.20,
    "compliance": 0.15,
}
ERROR_PENALTY = 25
WARNING_PENALTY = 5
INVALID_TOTAL_CAP = 59


def apply_rules(judged: QualityScore, report: Report) -> QualityScore:
    """Rules can only lower the judge's compliance score; the total is computed in code."""
    ceiling = 100 - ERROR_PENALTY * len(report.errors) - WARNING_PENALTY * len(report.warnings)
    compliance = max(0, min(judged.compliance, ceiling))
    parts = judged.model_dump(include=set(WEIGHTS)) | {"compliance": compliance}
    total = round(sum(parts[name] * weight for name, weight in WEIGHTS.items()))
    if report.errors:
        total = min(total, INVALID_TOTAL_CAP)
    suggestions = [f"Fix: {e}" for e in report.errors] + judged.suggestions
    return QualityScore(total=total, suggestions=suggestions[:8], **parts)


async def score_post(
    ctx: CampaignContext,
    llm: LLMClient,
    hook: str,
    content: PostContent,
    platform: Platform,
    report: Report,
    *,
    job_id: uuid.UUID | None = None,
) -> tuple[int | None, dict[str, Any]]:
    """Return `(total, breakdown)`. A judge outage leaves the post unscored, not lost."""
    prompt = render(
        "score",
        ctx=ctx,
        platform=platform.value,
        hook=hook,
        content=content.model_dump_json(include={"captions", "ctas", "hashtags"}),
        meta={"platform": platform.value},
    )
    try:
        judged = await llm.structured(
            prompt,
            QualityScore,
            tier="fast",
            temperature=0.1,
            max_tokens=3000,
            step_name="score",
            job_id=job_id,
        )
    except LLMError:
        return None, {"issues": report.issues, "judge_error": True}
    score = apply_rules(judged, report)
    return score.total, score.model_dump() | {"issues": report.issues}
