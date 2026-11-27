from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Asset
from app.models.enums import AssetKind
from app.repositories.pagination import Page, paginate


async def get_asset(db: AsyncSession, user_id: uuid.UUID, asset_id: uuid.UUID) -> Asset | None:
    return await db.scalar(select(Asset).where(Asset.id == asset_id, Asset.user_id == user_id))


async def list_assets(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    kind: AssetKind | None = None,
    brand_id: uuid.UUID | None = None,
) -> Page[Asset]:
    stmt = select(Asset).where(Asset.user_id == user_id, Asset.is_confirmed.is_(True))
    if kind:
        stmt = stmt.where(Asset.kind == kind)
    if brand_id:
        stmt = stmt.where(Asset.brand_id == brand_id)
    return await paginate(db, stmt, Asset, cursor=cursor, limit=limit)


async def count_confirmed(db: AsyncSession, user_id: uuid.UUID, ids: list[uuid.UUID]) -> int:
    stmt = select(Asset.id).where(
        Asset.user_id == user_id, Asset.id.in_(ids), Asset.is_confirmed.is_(True)
    )
    return len((await db.scalars(stmt)).all())


async def storage_keys(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    return list((await db.scalars(select(Asset.storage_key).where(Asset.user_id == user_id))).all())


async def stale_unconfirmed(db: AsyncSession, before: datetime, limit: int = 500) -> list[Asset]:
    """Maintenance only (all users): uploads that were never confirmed."""
    stmt = (
        select(Asset).where(Asset.is_confirmed.is_(False), Asset.created_at < before).limit(limit)
    )
    return list((await db.scalars(stmt)).all())
