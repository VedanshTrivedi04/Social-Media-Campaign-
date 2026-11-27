"""Single posts: manual edits, version history and per-post AI jobs."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chains.adapt import variant_platforms
from app.ai.chains.ai_edit import INDEXED_FIELDS
from app.ai.chains.context import brand_context
from app.ai.chains.post import FIELD_SCHEMAS, SCRIPT_FORMATS
from app.ai.validators import BrandRules, validate_post_content
from app.core.container import Resources
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import CalendarPost, Campaign, GenerationJob, PostContentVersion, Product, User
from app.models.enums import CampaignStatus, JobType, Platform, VersionSource
from app.repositories import brands as brands_repo
from app.repositories import campaigns as campaigns_repo
from app.repositories import jobs as jobs_repo
from app.repositories.pagination import Page
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import PostContent
from app.services import content as content_service
from app.services import jobs


async def get_post(db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID) -> CalendarPost:
    post = await campaigns_repo.get_post_full(db, user_id, post_id)
    if post is None:
        raise NotFound("post")
    return post


async def _owned(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, *, lock: bool = False
) -> tuple[CalendarPost, Campaign]:
    found = await campaigns_repo.get_post(db, user_id, post_id, lock=lock)
    if found is None:
        raise NotFound("post")
    return found


async def brand_rules_for(db: AsyncSession, user_id: uuid.UUID, campaign: Campaign) -> BrandRules:
    brand = await brands_repo.get_brand(db, user_id, campaign.brand_id)
    if brand is None:
        raise NotFound("brand")
    ctx = brand_context(brand)
    claims = [ctx.description, ctx.mission, ctx.usp, campaign.key_offer or "", *ctx.do_words]
    if campaign.product_id:
        product = await brands_repo.get_child(db, user_id, brand.id, Product, campaign.product_id)
        if product:
            claims += [product.name, product.offer or "", *product.features, *product.benefits]
    return BrandRules(tuple(ctx.dont_words), "\n".join(c for c in claims if c))


def rules_from_context(ctx: CampaignContext) -> BrandRules:
    return BrandRules(tuple(ctx.brand.dont_words), ctx.claim_source)


async def update_post(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, changes: dict[str, Any]
) -> CalendarPost:
    """Apply a manual edit. Rule breaks in the user's own text are flagged, not blocked."""
    content_changes: dict[str, Any] | None = changes.pop("content", None)
    post, campaign = await _owned(db, user_id, post_id, lock=True)
    if day := changes.get("day_number"):
        if day > campaign.duration_days:
            raise ValidationFailed("day_number is outside the campaign")
        post.post_date = campaign.start_date + timedelta(days=day - 1)
    for key, value in changes.items():
        setattr(post, key, value)
    if content_changes:
        row = await campaigns_repo.get_content(db, user_id, post_id)
        if row is None:
            raise Conflict("This post has no content yet")
        score = float(row.quality_score) if row.quality_score is not None else None
        merged = content_service.to_model(row).model_dump(mode="json") | content_changes
        try:
            model = PostContent.model_validate(merged)
        except ValueError as exc:
            raise ValidationFailed("The edited content is not valid") from exc
        report = validate_post_content(
            model, post.platform, await brand_rules_for(db, user_id, campaign)
        )
        breakdown = dict(row.score_breakdown or {}) | {"issues": report.issues, "stale": True}
        dumped = model.model_dump(mode="json")
        await content_service.save_content(
            db,
            user_id,
            post_id,
            {name: dumped[name] for name in content_changes},
            VersionSource.user,
            score=score,
            breakdown=breakdown,
        )
    await db.commit()
    return await get_post(db, user_id, post_id)


async def list_versions(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, *, cursor: str | None, limit: int
) -> Page[PostContentVersion]:
    await _owned(db, user_id, post_id)
    return await campaigns_repo.list_content_versions(
        db, user_id, post_id, cursor=cursor, limit=limit
    )


async def restore_version(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, version: int
) -> CalendarPost:
    await _owned(db, user_id, post_id, lock=True)
    old = await campaigns_repo.content_version(db, user_id, post_id, version)
    if old is None:
        raise NotFound("post_version")
    data = dict(old.data)
    await content_service.save_content(
        db,
        user_id,
        post_id,
        {name: data.get(name) for name in content_service.CONTENT_FIELDS},
        VersionSource.user,
        score=data.get("quality_score"),
        breakdown=data.get("score_breakdown"),
    )
    await db.commit()
    return await get_post(db, user_id, post_id)


async def _queue(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    post_id: uuid.UUID,
    job_type: JobType,
    params: dict[str, Any],
) -> GenerationJob:
    _, campaign = await _owned(db, user_id, post_id)

    async def guard(user: User) -> None:
        _, current = await _owned(db, user_id, post_id)
        if current.status == CampaignStatus.generating:
            raise Conflict("The campaign is being generated; try again when it finishes")
        if await jobs_repo.active_job_for_post(db, user_id, post_id):
            raise Conflict("Another job is already running for this post")

    return await jobs.create_job(
        resources,
        db,
        user_id,
        job_type,
        campaign_id=campaign.id,
        post_id=post_id,
        params=params,
        guard=guard,
    )


async def request_regeneration(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    post_id: uuid.UUID,
    field: str,
    instructions: str | None,
) -> GenerationJob:
    post, _ = await _owned(db, user_id, post_id)
    if field == "script" and post.format not in SCRIPT_FORMATS:
        raise ValidationFailed("Only reel and video posts have a script")
    if field != "all" and await campaigns_repo.get_content(db, user_id, post_id) is None:
        raise Conflict("This post has no content yet; regenerate all of it")
    return await _queue(
        resources,
        db,
        user_id,
        post_id,
        JobType.post,
        {"field": field, "instructions": instructions},
    )


async def request_ai_edit(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    post_id: uuid.UUID,
    params: dict[str, Any],
) -> GenerationJob:
    await _owned(db, user_id, post_id)
    row = await campaigns_repo.get_content(db, user_id, post_id)
    if row is None:
        raise Conflict("This post has no content yet")
    if params["action"] == "translate" and not params.get("target_language"):
        raise ValidationFailed("target_language is required to translate")
    if params.get("index") is not None and params["field"] not in INDEXED_FIELDS:
        raise ValidationFailed("index applies only to captions and ctas")
    if getattr(row, FIELD_SCHEMAS[params["field"]][1]) is None:
        raise ValidationFailed(f"This post has no {params['field']} to edit")
    return await _queue(resources, db, user_id, post_id, JobType.ai_edit, params)


async def request_variants(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    post_id: uuid.UUID,
    platforms: list[Platform],
) -> GenerationJob:
    post, _ = await _owned(db, user_id, post_id)
    if await campaigns_repo.get_content(db, user_id, post_id) is None:
        raise Conflict("This post has no content yet")
    if platforms != variant_platforms(post.platform, platforms):
        raise ValidationFailed("The post's own captions already cover its primary platform")
    return await _queue(
        resources,
        db,
        user_id,
        post_id,
        JobType.variants,
        {"platforms": [p.value for p in platforms]},
    )


async def request_image(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID
) -> GenerationJob:
    await _owned(db, user_id, post_id)
    if not resources.settings.feature_image_generation:
        raise Conflict("Image generation is not enabled", details={"feature": "image_generation"})
    if await campaigns_repo.get_content(db, user_id, post_id) is None:
        raise Conflict("This post has no content yet")
    return await _queue(resources, db, user_id, post_id, JobType.image, {})
