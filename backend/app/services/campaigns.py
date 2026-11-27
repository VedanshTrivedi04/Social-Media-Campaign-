"""Campaigns: CRUD, plan limits, duplication, calendar and generation requests."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import Conflict, NotFound, PlanLimit
from app.models import (
    CalendarPost,
    Campaign,
    CampaignStrategyVersion,
    GenerationJob,
    Persona,
    Product,
    User,
)
from app.models.enums import CampaignStatus, JobType
from app.repositories import brands as brands_repo
from app.repositories import campaigns as campaigns_repo
from app.repositories import jobs as jobs_repo
from app.repositories import users as users_repo
from app.repositories.pagination import Page
from app.services import credits, jobs
from app.services.account import month_start

AUDIT_CREATE = "campaign_create"
# Changing these would leave an existing calendar describing a different campaign.
LOCKED_AFTER_GENERATION = ("objective", "platforms")
GENERATION_JOB_TYPES = (JobType.campaign, JobType.strategy)


async def get_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, *, lock: bool = False
) -> Campaign:
    campaign = await campaigns_repo.get_campaign(db, user_id, campaign_id, lock=lock)
    if campaign is None:
        raise NotFound("campaign")
    return campaign


async def list_campaigns(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    brand_id: uuid.UUID | None,
    status: CampaignStatus | None,
) -> Page[Campaign]:
    return await campaigns_repo.list_campaigns(
        db, user_id, cursor=cursor, limit=limit, brand_id=brand_id, status=status
    )


async def _check_references(
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    product_id: uuid.UUID | None,
    persona_ids: list[uuid.UUID],
) -> None:
    """Everything a campaign points at must belong to the caller and to its brand."""
    if await brands_repo.get_brand(db, user_id, brand_id) is None:
        raise NotFound("brand")
    if product_id and not await brands_repo.get_child(db, user_id, brand_id, Product, product_id):
        raise NotFound("product")
    found = await brands_repo.personas_by_ids(db, user_id, brand_id, persona_ids)
    if len(found) != len(set(persona_ids)):
        raise NotFound(Persona.__name__.lower())


async def _check_monthly_limit(db: AsyncSession, user: User) -> None:
    # Counted from the audit trail, so deleting a campaign does not free up quota.
    created = await users_repo.count_audit_since(db, user.id, AUDIT_CREATE, month_start())
    limit = user.plan.max_campaigns_per_month
    if created >= limit:
        raise PlanLimit(
            f"The {user.plan.name} plan allows {limit} new campaign(s) per month",
            details={"limit": "max_campaigns_per_month", "max": limit},
        )


async def _insert(db: AsyncSession, user_id: uuid.UUID, values: dict[str, Any]) -> Campaign:
    campaign = Campaign(id=uuid.uuid4(), user_id=user_id, status=CampaignStatus.draft, **values)
    db.add(campaign)
    users_repo.add_audit(db, user_id, AUDIT_CREATE, "campaign", campaign.id)
    await db.commit()
    return campaign


async def create_campaign(db: AsyncSession, user_id: uuid.UUID, data: dict[str, Any]) -> Campaign:
    await _check_references(
        db, user_id, data["brand_id"], data.get("product_id"), data.get("persona_ids", [])
    )
    user = await credits.lock(db, user_id)
    await _check_monthly_limit(db, user)
    return await _insert(db, user_id, data)


async def update_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, changes: dict[str, Any]
) -> Campaign:
    campaign = await get_campaign(db, user_id, campaign_id, lock=True)
    if campaign.status == CampaignStatus.generating:
        raise Conflict("The campaign is being generated; try again when it finishes")
    posts = await campaigns_repo.calendar(db, user_id, campaign_id)
    if posts:
        changed = [
            f
            for f in LOCKED_AFTER_GENERATION
            if f in changes and changes[f] != getattr(campaign, f)
        ]
        if changed:
            raise Conflict(
                "These fields cannot change after generation; duplicate the campaign instead",
                details={"fields": changed},
            )
    if "status" in changes:
        if campaign.status not in (
            CampaignStatus.ready,
            CampaignStatus.active,
            CampaignStatus.completed,
        ):
            raise Conflict("Only a generated campaign can change status")
        changes["status"] = CampaignStatus(changes["status"])
    await _check_references(
        db,
        user_id,
        campaign.brand_id,
        changes.get("product_id", campaign.product_id),
        changes.get("persona_ids", campaign.persona_ids),
    )
    if "platforms" in changes:
        changes["platforms"] = [str(p) for p in changes["platforms"]]
    for key, value in changes.items():
        setattr(campaign, key, value)
    if "start_date" in changes:
        for post in posts:
            post.post_date = campaign.start_date + timedelta(days=post.day_number - 1)
    await db.commit()
    return campaign


async def delete_campaign(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> None:
    await get_campaign(db, user_id, campaign_id)
    for job in await jobs_repo.active_jobs_touching_campaign(db, user_id, campaign_id):
        await jobs.cancel_now(resources, db, user_id, job.id)
    await db.delete(await get_campaign(db, user_id, campaign_id, lock=True))
    await db.commit()


async def duplicate_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> Campaign:
    source = await get_campaign(db, user_id, campaign_id)
    values = {
        name: getattr(source, name)
        for name in (
            "brand_id",
            "product_id",
            "persona_ids",
            "objective",
            "start_date",
            "duration_days",
            "budget_inr",
            "platforms",
            "languages",
            "key_offer",
            "extra_instructions",
        )
    }
    values["name"] = f"{source.name[:150]} (copy)"
    user = await credits.lock(db, user_id)
    await _check_monthly_limit(db, user)
    return await _insert(db, user_id, values)


@dataclass
class CalendarView:
    campaign: Campaign
    strategy: CampaignStrategyVersion | None
    posts: list[CalendarPost]


async def calendar_view(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> CalendarView:
    campaign = await get_campaign(db, user_id, campaign_id)
    strategy = await campaigns_repo.current_strategy(db, user_id, campaign_id)
    posts = await campaigns_repo.calendar(db, user_id, campaign_id)
    return CalendarView(campaign, strategy, posts)


async def request_generation(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> GenerationJob:
    """Queue full generation. A failed campaign resumes from what was already saved."""
    await get_campaign(db, user_id, campaign_id)

    async def guard(_: User) -> None:
        campaign = await get_campaign(db, user_id, campaign_id, lock=True)
        running = await jobs_repo.active_job_for_campaign(
            db, user_id, campaign_id, GENERATION_JOB_TYPES
        )
        if running or campaign.status == CampaignStatus.generating:
            raise Conflict("This campaign is already being generated")
        if campaign.status not in (CampaignStatus.draft, CampaignStatus.failed):
            raise Conflict(
                "This campaign is already generated; regenerate individual posts instead"
            )
        campaign.status = CampaignStatus.generating

    return await jobs.create_job(
        resources, db, user_id, JobType.campaign, campaign_id=campaign_id, guard=guard
    )
