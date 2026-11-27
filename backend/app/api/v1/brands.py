from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.v1.common import JOB, LISTING, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import job_accepted, page_of
from app.core.deps import DB, CurrentUser, Res, VerifiedUser, generate_rate_limit, require_credits
from app.schemas.api.brands import (
    AutofillRequest,
    BrandCreate,
    BrandResponse,
    BrandUpdate,
    VoiceSamplesRequest,
)
from app.schemas.api.common import JobAccepted, PageResponse
from app.services import brands as brands_service

router = APIRouter(prefix="/brands", tags=["brands"])
CLEARABLE = frozenset({"website", "logo_asset_id"})


@router.get(
    "",
    summary="List brands",
    description="Newest first. Filter by industry.",
    response_model=PageResponse[BrandResponse],
    responses=errors(*LISTING),
)
async def list_brands(
    user: CurrentUser,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
    industry: Annotated[str | None, Query(max_length=120)] = None,
) -> PageResponse[BrandResponse]:
    page = await brands_service.list_brands(
        db, user.id, cursor=cursor, limit=limit, industry=industry
    )
    return page_of(page, BrandResponse)


@router.post(
    "",
    status_code=201,
    summary="Create a brand",
    description="Creates a Brand Kit. The plan limits how many brands you can have.",
    response_model=BrandResponse,
    responses=errors(*OWNED, "PLAN_LIMIT"),
)
async def create_brand(body: BrandCreate, user: CurrentUser, db: DB) -> BrandResponse:
    brand = await brands_service.create_brand(db, user.id, body.model_dump())
    return BrandResponse.model_validate(brand)


@router.post(
    "/autofill",
    status_code=202,
    summary="Draft a Brand Kit from a website",
    description="Queues a job whose result holds a suggested Brand Kit. Nothing is saved.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=[Depends(generate_rate_limit), Depends(require_credits("autofill"))],
)
async def autofill(
    body: AutofillRequest, user: VerifiedUser, resources: Res, db: DB
) -> JobAccepted:
    return job_accepted(await brands_service.request_autofill(resources, db, user.id, body.url))


@router.get(
    "/{brand_id}",
    summary="Get a brand",
    description="One Brand Kit.",
    response_model=BrandResponse,
    responses=errors(*OWNED),
)
async def get_brand(brand_id: uuid.UUID, user: CurrentUser, db: DB) -> BrandResponse:
    return BrandResponse.model_validate(await brands_service.get_brand(db, user.id, brand_id))


@router.patch(
    "/{brand_id}",
    summary="Update a brand",
    description="Partial update. `website` and `logo_asset_id` can be cleared with null.",
    response_model=BrandResponse,
    responses=errors(*OWNED),
)
async def update_brand(
    brand_id: uuid.UUID, body: BrandUpdate, user: CurrentUser, db: DB
) -> BrandResponse:
    brand = await brands_service.update_brand(db, user.id, brand_id, body.changes(CLEARABLE))
    return BrandResponse.model_validate(brand)


@router.delete(
    "/{brand_id}",
    status_code=204,
    summary="Delete a brand",
    description="Deletes the brand with its personas, products, competitors and campaigns.",
    response_model=None,
    responses=errors(*OWNED),
)
async def delete_brand(brand_id: uuid.UUID, user: CurrentUser, resources: Res, db: DB) -> Response:
    await brands_service.delete_brand(resources, db, user.id, brand_id)
    return Response(status_code=204)


@router.post(
    "/{brand_id}/voice-samples",
    status_code=202,
    summary="Teach the brand voice",
    description="Queues chunking and embedding of past posts, used as style references.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=[Depends(generate_rate_limit)],
)
async def voice_samples(
    brand_id: uuid.UUID, body: VoiceSamplesRequest, user: VerifiedUser, resources: Res, db: DB
) -> JobAccepted:
    job = await brands_service.request_voice_ingest(resources, db, user.id, brand_id, body.texts)
    return job_accepted(job)
