"""Brand-kit queries. Child rows are always joined to `brands` and filtered by owner."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Brand, BrandDocument, Competitor, Persona, Product
from app.repositories.pagination import Page, paginate

type BrandChild = Persona | Product | Competitor


async def list_brands(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    industry: str | None = None,
) -> Page[Brand]:
    stmt = select(Brand).where(Brand.user_id == user_id)
    if industry:
        stmt = stmt.where(func.lower(Brand.industry) == industry.lower())
    return await paginate(db, stmt, Brand, cursor=cursor, limit=limit)


async def get_brand(db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID) -> Brand | None:
    return await db.scalar(select(Brand).where(Brand.id == brand_id, Brand.user_id == user_id))


async def count_brands(db: AsyncSession, user_id: uuid.UUID) -> int:
    stmt = select(func.count(Brand.id)).where(Brand.user_id == user_id)
    return int(await db.scalar(stmt) or 0)


def _owned_children[C: Persona | Product | Competitor](
    model: type[C], user_id: uuid.UUID, brand_id: uuid.UUID
) -> Select[Any]:
    return (
        select(model)
        .join(Brand, model.brand_id == Brand.id)
        .where(model.brand_id == brand_id, Brand.user_id == user_id)
    )


async def list_children[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    *,
    cursor: str | None,
    limit: int,
) -> Page[C]:
    stmt = _owned_children(model, user_id, brand_id)
    return await paginate(db, stmt, model, cursor=cursor, limit=limit)


async def get_child[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    child_id: uuid.UUID,
) -> C | None:
    stmt = _owned_children(model, user_id, brand_id).where(model.id == child_id)
    result: C | None = await db.scalar(stmt)
    return result


async def personas_by_ids(
    db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID, ids: list[uuid.UUID]
) -> list[Persona]:
    if not ids:
        return []
    stmt = _owned_children(Persona, user_id, brand_id).where(Persona.id.in_(ids))
    return list((await db.scalars(stmt)).all())


async def clear_asset_references(db: AsyncSession, user_id: uuid.UUID, asset_id: uuid.UUID) -> None:
    await db.execute(
        update(Brand)
        .where(Brand.user_id == user_id, Brand.logo_asset_id == asset_id)
        .values(logo_asset_id=None)
    )
    owned = select(Brand.id).where(Brand.user_id == user_id)
    await db.execute(
        update(Product)
        .where(Product.brand_id.in_(owned), Product.image_asset_ids.contains([asset_id]))
        .values(image_asset_ids=func.array_remove(Product.image_asset_ids, asset_id))
        .execution_options(synchronize_session=False)
    )


# --- RAG documents -------------------------------------------------------------------


async def delete_documents(
    db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID, contents: list[str]
) -> None:
    owned = select(Brand.id).where(Brand.id == brand_id, Brand.user_id == user_id)
    await db.execute(
        delete(BrandDocument).where(
            BrandDocument.brand_id.in_(owned), BrandDocument.content.in_(contents)
        )
    )


async def has_documents(db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID) -> bool:
    stmt = (
        select(BrandDocument.id)
        .join(Brand, BrandDocument.brand_id == Brand.id)
        .where(BrandDocument.brand_id == brand_id, Brand.user_id == user_id)
        .limit(1)
    )
    return await db.scalar(stmt) is not None


async def similar_documents(
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    embedding: list[float],
    limit: int,
) -> list[BrandDocument]:
    stmt = (
        select(BrandDocument)
        .join(Brand, BrandDocument.brand_id == Brand.id)
        .where(BrandDocument.brand_id == brand_id, Brand.user_id == user_id)
        .order_by(BrandDocument.embedding.cosine_distance(embedding))
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())
