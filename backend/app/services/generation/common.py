"""Steps shared by the campaign pipeline and the single-post jobs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from app.ai import rag
from app.ai.chains.adapt import adapt_post
from app.ai.chains.context import build_context, rag_query
from app.ai.chains.score import score_post
from app.ai.validators import validate_post_content
from app.models import CalendarPost, Campaign, PlatformVariantRow, Product
from app.models.enums import Platform
from app.repositories import brands as brands_repo
from app.repositories import campaigns as campaigns_repo
from app.schemas.llm.calendar import CalendarSlot
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import PostContent
from app.schemas.llm.strategy import CampaignStrategy
from app.services import content as content_service
from app.services.generation.runtime import JobContext, JobFailed
from app.services.posts import rules_from_context


@dataclass(frozen=True)
class Loaded:
    campaign: Campaign
    ctx: CampaignContext
    strategy: CampaignStrategy | None


async def load_campaign(job: JobContext, campaign_id: uuid.UUID) -> Loaded:
    """Build the `CampaignContext`, including the top voice examples."""
    async with job.sessions() as db:
        campaign = await campaigns_repo.get_campaign(db, job.user_id, campaign_id)
        if campaign is None:
            raise JobFailed("The campaign no longer exists")
        brand = await brands_repo.get_brand(db, job.user_id, campaign.brand_id)
        if brand is None:
            raise JobFailed("The brand no longer exists")
        product = None
        if campaign.product_id:
            product = await brands_repo.get_child(
                db, job.user_id, brand.id, Product, campaign.product_id
            )
        personas = await brands_repo.personas_by_ids(
            db, job.user_id, brand.id, list(campaign.persona_ids)
        )
        current = await campaigns_repo.current_strategy(db, job.user_id, campaign_id)
    examples = await rag.retrieve_voice_examples(
        job.sessions,
        job.llm,
        job.user_id,
        brand.id,
        rag_query(campaign, brand, product),
        job.id,
    )
    return Loaded(
        campaign=campaign,
        ctx=build_context(campaign, brand, product, personas, examples),
        strategy=CampaignStrategy.model_validate(current.data) if current else None,
    )


def slot_from_post(post: CalendarPost, ctx: CampaignContext) -> CalendarSlot:
    festival = next((f.name for f in ctx.festivals if f.day_number == post.day_number), None)
    return CalendarSlot(
        day_number=post.day_number,
        platform=post.platform,
        format=post.format,
        pillar=post.pillar,
        funnel_stage=post.funnel_stage,
        topic=post.topic,
        hook=post.hook,
        post_time=post.post_time.strftime("%H:%M"),
        festival=festival,
    )


async def adapt_and_store(
    job: JobContext,
    ctx: CampaignContext,
    post: CalendarPost,
    content: PostContent,
    platforms: list[Platform],
) -> None:
    """Adapt for each platform, saving each variant as soon as it is ready."""
    for platform in platforms:
        variant, report = await adapt_post(
            ctx, post.topic, post.hook, content, platform, job.llm, job_id=job.id
        )
        await job.checkpoint()
        async with job.sessions() as db:
            if await campaigns_repo.get_post(db, job.user_id, post.id, lock=True) is None:
                return
            row = await campaigns_repo.get_variant(db, job.user_id, post.id, platform)
            if row is None:
                row = PlatformVariantRow(post_id=post.id, platform=platform)
                db.add(row)
            row.content = variant.model_dump(mode="json")
            row.char_count = report.char_count
            row.is_valid = report.is_valid
            row.issues = report.issues
            await db.commit()


async def score_and_store(job: JobContext, ctx: CampaignContext, post_id: uuid.UUID) -> None:
    """Score the latest content and attach the score to it and to its version snapshot."""
    async with job.sessions() as db:
        post = await campaigns_repo.get_post_full(db, job.user_id, post_id)
    if post is None or post.content is None:
        return
    content = content_service.to_model(post.content)
    version = post.content.version
    report = validate_post_content(content, post.platform, rules_from_context(ctx))
    total, breakdown = await score_post(
        ctx, job.llm, post.hook, content, post.platform, report, job_id=job.id
    )
    async with job.sessions() as db:
        if await campaigns_repo.get_post(db, job.user_id, post_id, lock=True) is None:
            return
        row = await campaigns_repo.get_content(db, job.user_id, post_id)
        if row is None or row.version != version:
            return  # edited meanwhile: this score describes old text
        row.quality_score = Decimal(total) if total is not None else None
        row.score_breakdown = breakdown
        await db.flush()
        snapshot = await campaigns_repo.content_version(db, job.user_id, post_id, version)
        if snapshot:
            snapshot.data = content_service.snapshot(row)
        await db.commit()
