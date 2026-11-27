"""Presigned uploads.

Clients upload to a staging key. Confirm inspects the bytes and writes them to a final
key, so re-using the still-valid upload URL afterwards cannot change a confirmed asset.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import NotFound, ValidationFailed
from app.models import Asset
from app.models.enums import AssetKind, AssetSource
from app.repositories import assets as assets_repo
from app.repositories import brands as brands_repo
from app.repositories.pagination import Page
from app.services.svg_sanitizer import UnsafeSVG, sanitize_svg

EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/svg+xml": "svg",
    "application/pdf": "pdf",
}


def staging_key(user_id: uuid.UUID, asset_id: uuid.UUID) -> str:
    return f"uploads/{user_id}/{asset_id}"


def final_key(user_id: uuid.UUID, asset_id: uuid.UUID, mime: str) -> str:
    return f"assets/{user_id}/{asset_id}.{EXTENSIONS.get(mime, 'bin')}"


def matches_signature(data: bytes, mime: str) -> bool:
    if mime == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mime == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if mime == "application/pdf":
        return data.startswith(b"%PDF-")
    return mime == "image/svg+xml"  # validated by the sanitiser


async def create_upload(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    kind: str,
    mime: str,
    size: int,
    brand_id: uuid.UUID | None,
) -> tuple[Asset, str]:
    settings = resources.settings
    if size > settings.max_upload_bytes:
        raise ValidationFailed("The file is larger than the 10 MB limit")
    if brand_id and await brands_repo.get_brand(db, user_id, brand_id) is None:
        raise NotFound("brand")
    asset_id = uuid.uuid4()
    key = staging_key(user_id, asset_id)
    asset = Asset(
        id=asset_id,
        user_id=user_id,
        brand_id=brand_id,
        kind=AssetKind(kind),
        storage_key=key,
        mime=mime,
        size_bytes=size,
        source=AssetSource.upload,
    )
    db.add(asset)
    await db.commit()
    url = resources.storage.presign_put(key, mime, size, settings.presign_ttl_sec)
    return asset, url


async def get_asset(db: AsyncSession, user_id: uuid.UUID, asset_id: uuid.UUID) -> Asset:
    asset = await assets_repo.get_asset(db, user_id, asset_id)
    if asset is None:
        raise NotFound("asset")
    return asset


async def confirm_upload(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, asset_id: uuid.UUID
) -> Asset:
    asset = await get_asset(db, user_id, asset_id)
    if asset.is_confirmed:
        return asset
    storage, key = resources.storage, asset.storage_key
    info = await storage.head(key)
    if info is None:
        raise ValidationFailed("No uploaded file was found for this asset")

    async def reject(reason: str) -> ValidationFailed:
        await storage.delete(key)
        return ValidationFailed(reason)

    if info.size > resources.settings.max_upload_bytes or info.size != asset.size_bytes:
        raise await reject("The uploaded file size does not match the request")
    if info.content_type.split(";")[0].strip() != asset.mime:
        raise await reject("The uploaded file type does not match the request")
    data = await storage.get(key)
    if not matches_signature(data, asset.mime):
        raise await reject("The file contents do not match its declared type")
    if asset.mime == "image/svg+xml":
        try:
            data = sanitize_svg(data)
        except UnsafeSVG as exc:
            raise await reject(str(exc)) from exc
    destination = final_key(user_id, asset.id, asset.mime)
    await storage.put(destination, data, asset.mime)
    await storage.delete(key)
    asset.storage_key = destination
    asset.size_bytes = len(data)
    asset.is_confirmed = True
    await db.commit()
    return asset


def download_url(resources: Resources, asset: Asset, filename: str | None = None) -> str | None:
    if not asset.is_confirmed:
        return None
    # SVG and PDF are served as downloads so they never execute in the storage origin.
    if filename is None and asset.mime in ("image/svg+xml", "application/pdf"):
        filename = asset.storage_key.rsplit("/", 1)[-1]
    return resources.storage.presign_get(
        asset.storage_key, resources.settings.presign_ttl_sec, filename
    )


async def list_assets(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    kind: AssetKind | None,
    brand_id: uuid.UUID | None,
) -> Page[Asset]:
    return await assets_repo.list_assets(
        db, user_id, cursor=cursor, limit=limit, kind=kind, brand_id=brand_id
    )


async def delete_asset(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, asset_id: uuid.UUID
) -> None:
    asset = await get_asset(db, user_id, asset_id)
    await resources.storage.delete(asset.storage_key)
    await brands_repo.clear_asset_references(db, user_id, asset_id)
    await db.delete(asset)
    await db.commit()
