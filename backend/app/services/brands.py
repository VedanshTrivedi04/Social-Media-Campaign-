"""Brand Kit: brands and their personas, products and competitors."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import NotFound, PlanLimit, ValidationFailed
from app.models import Brand, Competitor, GenerationJob, Persona, Product
from app.models.enums import AssetKind, JobType
from app.repositories import assets as assets_repo
from app.repositories import brands as brands_repo
from app.repositories import campaigns as campaigns_repo
from app.repositories import jobs as jobs_repo
from app.repositories.pagination import Page
from app.services import credits, jobs

RESOURCE_NAMES: dict[type, str] = {
    Persona: "persona",
    Product: "product",
    Competitor: "competitor",
}


async def _check_assets(
    db: AsyncSession, user_id: uuid.UUID, ids: list[uuid.UUID], kind: AssetKind
) -> None:
    """Referenced assets must be the caller's, confirmed and of the right kind."""
    for asset_id in ids:
        asset = await assets_repo.get_asset(db, user_id, asset_id)
        if asset is None:
            raise NotFound("asset")
        if not asset.is_confirmed or asset.kind != kind:
            raise ValidationFailed(f"Asset {asset_id} is not a confirmed {kind.value} upload")


async def get_brand(db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID) -> Brand:
    brand = await brands_repo.get_brand(db, user_id, brand_id)
    if brand is None:
        raise NotFound("brand")
    return brand


async def list_brands(
    db: AsyncSession, user_id: uuid.UUID, *, cursor: str | None, limit: int, industry: str | None
) -> Page[Brand]:
    return await brands_repo.list_brands(db, user_id, cursor=cursor, limit=limit, industry=industry)


async def create_brand(db: AsyncSession, user_id: uuid.UUID, data: dict[str, Any]) -> Brand:
    # The user row lock serialises concurrent creates so the plan limit holds.
    user = await credits.lock(db, user_id)
    plan = user.plan
    if await brands_repo.count_brands(db, user_id) >= plan.max_brands:
        raise PlanLimit(
            f"The {plan.name} plan allows {plan.max_brands} brand(s)",
            details={"limit": "max_brands", "max": plan.max_brands},
        )
    if data.get("logo_asset_id"):
        await _check_assets(db, user_id, [data["logo_asset_id"]], AssetKind.logo)
    brand = Brand(user_id=user_id, **data)
    db.add(brand)
    await db.commit()
    return brand


async def update_brand(
    db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID, changes: dict[str, Any]
) -> Brand:
    brand = await get_brand(db, user_id, brand_id)
    if changes.get("logo_asset_id"):
        await _check_assets(db, user_id, [changes["logo_asset_id"]], AssetKind.logo)
    for key, value in changes.items():
        setattr(brand, key, value)
    await db.commit()
    return brand


async def delete_brand(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, brand_id: uuid.UUID
) -> None:
    brand = await get_brand(db, user_id, brand_id)
    page = await campaigns_repo.list_campaigns(
        db, user_id, cursor=None, limit=100, brand_id=brand_id
    )
    for campaign in page.items:
        for job in await jobs_repo.active_jobs_touching_campaign(db, user_id, campaign.id):
            await jobs.cancel_now(resources, db, user_id, job.id)
    await db.delete(brand)
    await db.commit()


# --- children ------------------------------------------------------------------------


async def list_children[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    *,
    cursor: str | None,
    limit: int,
) -> Page[C]:
    await get_brand(db, user_id, brand_id)
    return await brands_repo.list_children(db, user_id, brand_id, model, cursor=cursor, limit=limit)


async def get_child[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    child_id: uuid.UUID,
) -> C:
    child = await brands_repo.get_child(db, user_id, brand_id, model, child_id)
    if child is None:
        raise NotFound(RESOURCE_NAMES[model])
    return child


async def create_child[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    data: dict[str, Any],
) -> C:
    await get_brand(db, user_id, brand_id)
    if data.get("image_asset_ids"):
        await _check_assets(db, user_id, data["image_asset_ids"], AssetKind.product)
    child = model(brand_id=brand_id, **data)
    db.add(child)
    await db.commit()
    return child


async def update_child[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    child_id: uuid.UUID,
    changes: dict[str, Any],
) -> C:
    child = await get_child(db, user_id, brand_id, model, child_id)
    if changes.get("image_asset_ids"):
        await _check_assets(db, user_id, changes["image_asset_ids"], AssetKind.product)
    for key, value in changes.items():
        setattr(child, key, value)
    if isinstance(child, Persona):
        low, high = child.age_min, child.age_max
        if low is not None and high is not None and low > high:
            raise ValidationFailed("age_min must not be greater than age_max")
    await db.commit()
    return child


async def delete_child[C: Persona | Product | Competitor](
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    model: type[C],
    child_id: uuid.UUID,
) -> None:
    await db.delete(await get_child(db, user_id, brand_id, model, child_id))
    await db.commit()


# --- AI jobs -------------------------------------------------------------------------


async def request_autofill(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, url: str
) -> GenerationJob:
    return await jobs.create_job(resources, db, user_id, JobType.autofill, params={"url": url})


async def request_voice_ingest(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    brand_id: uuid.UUID,
    texts: list[str],
) -> GenerationJob:
    await get_brand(db, user_id, brand_id)
    return await jobs.create_job(
        resources,
        db,
        user_id,
        JobType.voice_ingest,
        params={"brand_id": str(brand_id), "texts": texts},
    )
