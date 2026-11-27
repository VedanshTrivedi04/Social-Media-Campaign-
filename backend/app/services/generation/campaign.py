"""Full campaign pipeline. Every step is persisted and skipped on re-run."""

from __future__ import annotations

import asyncio
import uuid
from datetime import time, timedelta
from typing import Any

import structlog

from app.ai.chains.adapt import variant_platforms
from app.ai.chains.calendar import generate_calendar
from app.ai.chains.post import generate_post
from app.ai.chains.strategy import generate_strategy
from app.ai.client import LLMError
from app.models import CalendarPost
from app.models.enums import StrategyAuthor, VersionSource
from app.repositories import campaigns as campaigns_repo
from app.schemas.llm.strategy import CampaignStrategy
from app.services import content as content_service
from app.services.generation import common
from app.services.generation.runtime import JobCancelled, JobContext, JobFailed
from app.services.strategy import add_version

log = structlog.get_logger(__name__)


async def _ensure_strategy(job: JobContext, loaded: common.Loaded) -> CampaignStrategy:
    campaign_id = loaded.campaign.id
    async with job.sessions() as db:
        existing = await campaigns_repo.current_strategy(db, job.user_id, campaign_id)
        if existing:
            return CampaignStrategy.model_validate(existing.data)
    strategy = await generate_strategy(loaded.ctx, job.llm, job_id=job.id)
    await job.checkpoint()
    async with job.sessions() as db:
        row = await add_version(
            db, job.user_id, campaign_id, strategy.model_dump(mode="json"), StrategyAuthor.ai
        )
        await db.commit()
    await job.partial("strategy", row.id)
    return strategy


async def _ensure_calendar(
    job: JobContext, loaded: common.Loaded, strategy: CampaignStrategy
) -> list[CalendarPost]:
    campaign = loaded.campaign
    async with job.sessions() as db:
        posts = await campaigns_repo.calendar(db, job.user_id, campaign.id)
    if posts:
        return posts
    slots = await generate_calendar(loaded.ctx, strategy, job.llm, job_id=job.id)
    await job.checkpoint()
    posts = [
        CalendarPost(
            id=uuid.uuid4(),
            campaign_id=campaign.id,
            day_number=slot.day_number,
            post_date=campaign.start_date + timedelta(days=slot.day_number - 1),
            platform=slot.platform,
            format=slot.format,
            pillar=slot.pillar,
            funnel_stage=slot.funnel_stage,
            topic=slot.topic,
            hook=slot.hook,
            post_time=time.fromisoformat(slot.post_time),
            position=position,
        )
        for position, slot in enumerate(slots)
    ]
    async with job.sessions() as db:
        db.add_all(posts)
        await db.commit()
    async with job.sessions() as db:
        saved = await campaigns_repo.calendar(db, job.user_id, campaign.id)
    await job.partial("calendar", campaign.id)
    return saved


async def _process_post(
    job: JobContext, loaded: common.Loaded, strategy: CampaignStrategy, post_id: uuid.UUID
) -> None:
    """Content, then platform variants, then score; each saved as soon as it exists."""
    await job.checkpoint()
    async with job.sessions() as db:
        post = await campaigns_repo.get_post_full(db, job.user_id, post_id)
    if post is None:
        return  # deleted while the job was running
    slot = common.slot_from_post(post, loaded.ctx)
    if post.content is None:
        content, report = await generate_post(loaded.ctx, strategy, slot, job.llm, job_id=job.id)
        await job.checkpoint()
        async with job.sessions() as db:
            await content_service.save_content(
                db,
                job.user_id,
                post_id,
                content.model_dump(mode="json"),
                VersionSource.ai,
                breakdown={"issues": report.issues},
            )
            await db.commit()
        scored = False
    else:
        content = content_service.to_model(post.content)
        scored = post.content.quality_score is not None

    existing = {v.platform for v in post.variants}
    wanted = variant_platforms(post.platform, loaded.ctx.platforms)
    missing = [p for p in wanted if p not in existing]
    if missing:
        await job.checkpoint()
        await common.adapt_and_store(job, loaded.ctx, post, content, missing)
    if not scored:
        await job.checkpoint()
        await common.score_and_store(job, loaded.ctx, post_id)


async def run(job: JobContext) -> dict[str, Any]:
    if job.campaign_id is None:
        raise JobFailed("The campaign no longer exists")
    loaded = await common.load_campaign(job, job.campaign_id)
    total = 2 + loaded.campaign.duration_days
    await job.progress("context", 0, total)

    strategy = await _ensure_strategy(job, loaded)
    await job.progress("strategy", 1, total)
    await job.checkpoint()
    posts = await _ensure_calendar(job, loaded, strategy)
    await job.progress("calendar", 2, total)

    done = 0
    failed: list[dict[str, Any]] = []
    gate = asyncio.Semaphore(job.settings.post_concurrency)
    counter = asyncio.Lock()

    async def worker(post: CalendarPost) -> None:
        nonlocal done
        async with gate:
            try:
                await _process_post(job, loaded, strategy, post.id)
            except JobCancelled:
                raise
            except LLMError as exc:
                log.warning("post_failed", post_id=str(post.id), error=str(exc)[:300])
                failed.append({"post_id": str(post.id), "day_number": post.day_number})
                return
            async with counter:
                done += 1
                await job.partial("post", post.id)
                await job.progress("posts", 2 + done, total)

    # Let every task finish or stop before reporting, so nothing writes after settlement.
    outcomes = await asyncio.gather(*(worker(p) for p in posts), return_exceptions=True)
    errors = [o for o in outcomes if isinstance(o, BaseException)]
    if errors:
        cancelled = next((e for e in errors if isinstance(e, JobCancelled)), None)
        raise cancelled or errors[0]

    result: dict[str, Any] = {
        "campaign_id": str(loaded.campaign.id),
        "posts_total": len(posts),
        "posts_completed": done,
        "posts_failed": sorted(failed, key=lambda f: f["day_number"]),
    }
    if failed:
        raise JobFailed(
            f"{len(failed)} of {len(posts)} posts could not be generated. Completed work is "
            "saved; run generation again to finish.",
            result={**result, "partial": True},
        )
    return result
