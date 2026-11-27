from __future__ import annotations

import uuid

from fastapi import APIRouter, Response

from app.api.v1.common import LISTING, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import asset_response
from app.core.deps import DB, CurrentUser, Res, VerifiedUser
from app.models.enums import AssetKind
from app.schemas.api.assets import AssetResponse, UploadUrlRequest, UploadUrlResponse
from app.schemas.api.common import PageResponse
from app.services import assets as assets_service

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post(
    "/upload-url",
    status_code=201,
    summary="Get an upload URL",
    description="Returns a presigned PUT URL valid for 15 minutes. PNG, JPEG, WebP, SVG or "
    "PDF up to 10 MB. Send exactly the returned headers, then confirm.",
    response_model=UploadUrlResponse,
    responses=errors(*OWNED, "EMAIL_NOT_VERIFIED"),
)
async def upload_url(
    body: UploadUrlRequest, user: VerifiedUser, resources: Res, db: DB
) -> UploadUrlResponse:
    asset, url = await assets_service.create_upload(
        resources,
        db,
        user.id,
        kind=body.kind,
        mime=body.mime,
        size=body.size,
        brand_id=body.brand_id,
    )
    return UploadUrlResponse(
        asset_id=asset.id,
        upload_url=url,
        headers={"Content-Type": body.mime},
        expires_in=resources.settings.presign_ttl_sec,
    )


@router.post(
    "/{asset_id}/confirm",
    summary="Confirm an upload",
    description="Verifies the stored object's size, type and contents; SVGs are sanitised.",
    response_model=AssetResponse,
    responses=errors(*OWNED, "EMAIL_NOT_VERIFIED"),
)
async def confirm(asset_id: uuid.UUID, user: VerifiedUser, resources: Res, db: DB) -> AssetResponse:
    asset = await assets_service.confirm_upload(resources, db, user.id, asset_id)
    return asset_response(resources, asset)


@router.get(
    "",
    summary="List assets",
    description="Confirmed assets with temporary download URLs.",
    response_model=PageResponse[AssetResponse],
    responses=errors(*LISTING),
)
async def list_assets(
    user: CurrentUser,
    resources: Res,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
    kind: AssetKind | None = None,
    brand_id: uuid.UUID | None = None,
) -> PageResponse[AssetResponse]:
    page = await assets_service.list_assets(
        db, user.id, cursor=cursor, limit=limit, kind=kind, brand_id=brand_id
    )
    return PageResponse(
        items=[asset_response(resources, a) for a in page.items], next_cursor=page.next_cursor
    )


@router.delete(
    "/{asset_id}",
    status_code=204,
    summary="Delete an asset",
    description="Removes the file and any references to it.",
    response_model=None,
    responses=errors(*OWNED),
)
async def delete_asset(asset_id: uuid.UUID, user: CurrentUser, resources: Res, db: DB) -> Response:
    await assets_service.delete_asset(resources, db, user.id, asset_id)
    return Response(status_code=204)
