"""Campaign, strategy and calendar-post queries.

Child lookups join up to `campaigns` and filter on `user_id` in the same statement.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    CalendarPost,
    Campaign,
    CampaignStrategyVersion,
    PlatformVariantRow,
    PostContentRow,
    PostContentVersion,
)
from app.models.enums import CampaignStatus, Platform
from app.repositories.pagination import Page, paginate


async def list_campaigns(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    brand_id: uuid.UUID | None = None,
    status: CampaignStatus | None = None,
) -> Page[Campaign]:
    stmt = select(Campaign).where(Campaign.user_id == user_id)
    if brand_id:
        stmt = stmt.where(Campaign.brand_id == brand_id)
    if status:
        stmt = stmt.where(Campaign.status == status)
    return await paginate(db, stmt, Campaign, cursor=cursor, limit=limit)


async def get_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, *, lock: bool = False
) -> Campaign | None:
    stmt = select(Campaign).where(Campaign.id == campaign_id, Campaign.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(stmt)


# --- strategy ------------------------------------------------------------------------


async def current_strategy(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> CampaignStrategyVersion | None:
    stmt = (
        select(CampaignStrategyVersion)
        .join(Campaign, CampaignStrategyVersion.campaign_id == Campaign.id)
        .where(
            Campaign.id == campaign_id,
            Campaign.user_id == user_id,
            CampaignStrategyVersion.is_current.is_(True),
        )
    )
    return await db.scalar(stmt)


async def strategy_version(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, version: int
) -> CampaignStrategyVersion | None:
    stmt = (
        select(CampaignStrategyVersion)
        .join(Campaign, CampaignStrategyVersion.campaign_id == Campaign.id)
        .where(
            Campaign.id == campaign_id,
            Campaign.user_id == user_id,
            CampaignStrategyVersion.version == version,
        )
    )
    return await db.scalar(stmt)


async def list_strategy_versions(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, *, cursor: str | None, limit: int
) -> Page[CampaignStrategyVersion]:
    stmt = (
        select(CampaignStrategyVersion)
        .join(Campaign, CampaignStrategyVersion.campaign_id == Campaign.id)
        .where(Campaign.id == campaign_id, Campaign.user_id == user_id)
    )
    return await paginate(db, stmt, CampaignStrategyVersion, cursor=cursor, limit=limit)


async def next_strategy_version(db: AsyncSession, campaign_id: uuid.UUID) -> int:
    """Callers must have verified ownership and hold the campaign row lock."""
    stmt = select(func.max(CampaignStrategyVersion.version)).where(
        CampaignStrategyVersion.campaign_id == campaign_id
    )
    return int(await db.scalar(stmt) or 0) + 1


async def clear_current_strategy(db: AsyncSession, campaign_id: uuid.UUID) -> None:
    await db.execute(
        update(CampaignStrategyVersion)
        .where(
            CampaignStrategyVersion.campaign_id == campaign_id,
            CampaignStrategyVersion.is_current.is_(True),
        )
        .values(is_current=False)
    )


# --- posts ---------------------------------------------------------------------------


async def calendar(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> list[CalendarPost]:
    stmt = (
        select(CalendarPost)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(Campaign.id == campaign_id, Campaign.user_id == user_id)
        .options(selectinload(CalendarPost.content), selectinload(CalendarPost.variants))
        .order_by(CalendarPost.day_number, CalendarPost.position, CalendarPost.post_time)
        .execution_options(populate_existing=True)
    )
    return list((await db.scalars(stmt)).all())


async def get_post(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, *, lock: bool = False
) -> tuple[CalendarPost, Campaign] | None:
    stmt = (
        select(CalendarPost, Campaign)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(CalendarPost.id == post_id, Campaign.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update(of=CalendarPost)
    row = (await db.execute(stmt)).first()
    return (row[0], row[1]) if row else None


async def get_post_full(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID
) -> CalendarPost | None:
    stmt = (
        select(CalendarPost)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(CalendarPost.id == post_id, Campaign.user_id == user_id)
        .options(selectinload(CalendarPost.content), selectinload(CalendarPost.variants))
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def get_content(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID
) -> PostContentRow | None:
    stmt = (
        select(PostContentRow)
        .join(CalendarPost, PostContentRow.post_id == CalendarPost.id)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(CalendarPost.id == post_id, Campaign.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def list_content_versions(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, *, cursor: str | None, limit: int
) -> Page[PostContentVersion]:
    stmt = (
        select(PostContentVersion)
        .join(CalendarPost, PostContentVersion.post_id == CalendarPost.id)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(CalendarPost.id == post_id, Campaign.user_id == user_id)
    )
    return await paginate(db, stmt, PostContentVersion, cursor=cursor, limit=limit)


async def content_version(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, version: int
) -> PostContentVersion | None:
    stmt = (
        select(PostContentVersion)
        .join(CalendarPost, PostContentVersion.post_id == CalendarPost.id)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(
            CalendarPost.id == post_id,
            Campaign.user_id == user_id,
            PostContentVersion.version == version,
        )
    )
    return await db.scalar(stmt)


async def get_variant(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID, platform: Platform
) -> PlatformVariantRow | None:
    stmt = (
        select(PlatformVariantRow)
        .join(CalendarPost, PlatformVariantRow.post_id == CalendarPost.id)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(
            CalendarPost.id == post_id,
            Campaign.user_id == user_id,
            PlatformVariantRow.platform == platform,
        )
    )
    return await db.scalar(stmt)


async def hooks_for_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, *, exclude: uuid.UUID
) -> list[str]:
    stmt = (
        select(CalendarPost.hook)
        .join(Campaign, CalendarPost.campaign_id == Campaign.id)
        .where(Campaign.id == campaign_id, Campaign.user_id == user_id, CalendarPost.id != exclude)
    )
    return list((await db.scalars(stmt)).all())
