"""Campaign strategy versions."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import Conflict, NotFound
from app.models import CampaignStrategyVersion, GenerationJob, User
from app.models.enums import CampaignStatus, JobType, StrategyAuthor
from app.repositories import campaigns as campaigns_repo
from app.repositories import jobs as jobs_repo
from app.repositories.pagination import Page
from app.services import jobs
from app.services.campaigns import GENERATION_JOB_TYPES, get_campaign


async def get_current(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> CampaignStrategyVersion:
    await get_campaign(db, user_id, campaign_id)
    strategy = await campaigns_repo.current_strategy(db, user_id, campaign_id)
    if strategy is None:
        raise NotFound("strategy")
    return strategy


async def add_version(
    db: AsyncSession,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    data: dict[str, Any],
    author: StrategyAuthor,
) -> CampaignStrategyVersion:
    """Make `data` the new current version. Does not commit."""
    await get_campaign(db, user_id, campaign_id, lock=True)
    version = await campaigns_repo.next_strategy_version(db, campaign_id)
    await campaigns_repo.clear_current_strategy(db, campaign_id)
    row = CampaignStrategyVersion(
        campaign_id=campaign_id,
        version=version,
        data=data,
        is_current=True,
        created_by=author,
    )
    db.add(row)
    await db.flush()
    return row


async def _ensure_not_generating(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> None:
    campaign = await get_campaign(db, user_id, campaign_id, lock=True)
    running = await jobs_repo.active_job_for_campaign(
        db, user_id, campaign_id, GENERATION_JOB_TYPES
    )
    if running or campaign.status == CampaignStatus.generating:
        raise Conflict("The strategy is being generated; try again when it finishes")


async def user_update(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, data: dict[str, Any]
) -> CampaignStrategyVersion:
    await get_current(db, user_id, campaign_id)
    await _ensure_not_generating(db, user_id, campaign_id)
    row = await add_version(db, user_id, campaign_id, data, StrategyAuthor.user)
    await db.commit()
    return row


async def list_versions(
    db: AsyncSession,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
) -> Page[CampaignStrategyVersion]:
    await get_campaign(db, user_id, campaign_id)
    return await campaigns_repo.list_strategy_versions(
        db, user_id, campaign_id, cursor=cursor, limit=limit
    )


async def restore(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, version: int
) -> CampaignStrategyVersion:
    """History is append-only: restoring copies the old data into a new version."""
    await get_campaign(db, user_id, campaign_id)
    old = await campaigns_repo.strategy_version(db, user_id, campaign_id, version)
    if old is None:
        raise NotFound("strategy_version")
    await _ensure_not_generating(db, user_id, campaign_id)
    row = await add_version(db, user_id, campaign_id, dict(old.data), old.created_by)
    await db.commit()
    return row


async def request_regeneration(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    instructions: str | None,
) -> GenerationJob:
    await get_current(db, user_id, campaign_id)

    async def guard(_: User) -> None:
        await _ensure_not_generating(db, user_id, campaign_id)

    return await jobs.create_job(
        resources,
        db,
        user_id,
        JobType.strategy,
        campaign_id=campaign_id,
        params={"instructions": instructions},
        guard=guard,
    )
