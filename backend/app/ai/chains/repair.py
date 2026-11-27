"""Validate, then let a fast model repair the output at most twice."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from pydantic import BaseModel

from app.ai.client import LLMClient, LLMError
from app.ai.rendering import render
from app.ai.validators import LIMIT_TEXT, Report
from app.models.enums import Platform
from app.schemas.llm.context import CampaignContext

MAX_REPAIRS = 2


async def repair_output[S: BaseModel](
    ctx: CampaignContext,
    llm: LLMClient,
    output: S,
    issues: list[str],
    platform: Platform,
    *,
    job_id: uuid.UUID | None = None,
) -> S:
    prompt = render(
        "repair",
        ctx=ctx,
        content=output.model_dump_json(),
        issues=issues,
        limits=LIMIT_TEXT[platform],
        meta={"platform": platform.value},
    )
    return await llm.structured(
        prompt,
        type(output),
        tier="fast",
        temperature=0.2,
        max_tokens=8000,
        step_name="repair",
        job_id=job_id,
    )


async def validate_and_repair[S: BaseModel](
    ctx: CampaignContext,
    llm: LLMClient,
    output: S,
    validate: Callable[[S], Report],
    platform: Platform,
    *,
    job_id: uuid.UUID | None = None,
) -> tuple[S, Report]:
    """Return the best output and its report. A report with errors means repair failed."""
    report = validate(output)
    for _ in range(MAX_REPAIRS):
        if report.is_valid:
            break
        try:
            candidate = await repair_output(
                ctx, llm, output, report.errors, platform, job_id=job_id
            )
        except LLMError:
            break  # keep the flagged original rather than losing the content
        output, report = candidate, validate(candidate)
    return output, report
