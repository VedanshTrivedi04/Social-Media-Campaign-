from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response

from app.api.v1.common import JOB, LISTING, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import job_accepted, page_of, post_response
from app.core.deps import DB, CurrentUser, Res, VerifiedUser, generate_rate_limit
from app.models.enums import CampaignStatus
from app.schemas.api.campaigns import (
    CalendarResponse,
    CampaignCreate,
    CampaignResponse,
    CampaignUpdate,
    RegenerateStrategyRequest,
    StrategyResponse,
    StrategyUpdate,
    StrategyVersionPage,
)
from app.schemas.api.common import JobAccepted, PageResponse
from app.services import campaigns as campaigns_service
from app.services import strategy as strategy_service

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
CLEARABLE = frozenset({"product_id", "key_offer", "extra_instructions"})


@router.get(
    "",
    summary="List campaigns",
    description="Newest first. Filter by brand or status.",
    response_model=PageResponse[CampaignResponse],
    responses=errors(*LISTING),
)
async def list_campaigns(
    user: CurrentUser,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
    brand_id: uuid.UUID | None = None,
    status: CampaignStatus | None = None,
) -> PageResponse[CampaignResponse]:
    page = await campaigns_service.list_campaigns(
        db, user.id, cursor=cursor, limit=limit, brand_id=brand_id, status=status
    )
    return page_of(page, CampaignResponse)


@router.post(
    "",
    status_code=201,
    summary="Create a campaign",
    description="Creates a draft 15-day campaign. The plan limits campaigns per month.",
    response_model=CampaignResponse,
    responses=errors(*OWNED, "PLAN_LIMIT"),
)
async def create_campaign(body: CampaignCreate, user: CurrentUser, db: DB) -> CampaignResponse:
    data = body.model_dump()
    data["platforms"] = [p.value for p in body.platforms]
    data["languages"] = [lang.value for lang in body.languages]
    campaign = await campaigns_service.create_campaign(db, user.id, data)
    return CampaignResponse.model_validate(campaign)


@router.get(
    "/{campaign_id}",
    summary="Get a campaign",
    description="One campaign.",
    response_model=CampaignResponse,
    responses=errors(*OWNED),
)
async def get_campaign(campaign_id: uuid.UUID, user: CurrentUser, db: DB) -> CampaignResponse:
    campaign = await campaigns_service.get_campaign(db, user.id, campaign_id)
    return CampaignResponse.model_validate(campaign)


@router.patch(
    "/{campaign_id}",
    summary="Update a campaign",
    description="Objective and platforms are fixed once a calendar exists. Changing the start "
    "date moves every post.",
    response_model=CampaignResponse,
    responses=errors(*OWNED, "CONFLICT"),
)
async def update_campaign(
    campaign_id: uuid.UUID, body: CampaignUpdate, user: CurrentUser, db: DB
) -> CampaignResponse:
    changes = body.changes(CLEARABLE)
    if "languages" in changes:
        changes["languages"] = [str(lang) for lang in changes["languages"]]
    campaign = await campaigns_service.update_campaign(db, user.id, campaign_id, changes)
    return CampaignResponse.model_validate(campaign)


@router.delete(
    "/{campaign_id}",
    status_code=204,
    summary="Delete a campaign",
    description="Cancels running jobs (refunding them) and deletes the campaign.",
    response_model=None,
    responses=errors(*OWNED),
)
async def delete_campaign(
    campaign_id: uuid.UUID, user: CurrentUser, resources: Res, db: DB
) -> Response:
    await campaigns_service.delete_campaign(resources, db, user.id, campaign_id)
    return Response(status_code=204)


@router.post(
    "/{campaign_id}/generate",
    status_code=202,
    summary="Generate the campaign",
    description="Queues strategy, calendar and posts. A failed campaign resumes from saved "
    "work. Credits are reserved now and refunded if the job fails.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=[Depends(generate_rate_limit)],
)
async def generate(
    campaign_id: uuid.UUID, user: VerifiedUser, resources: Res, db: DB
) -> JobAccepted:
    job = await campaigns_service.request_generation(resources, db, user.id, campaign_id)
    return job_accepted(job)


@router.post(
    "/{campaign_id}/duplicate",
    status_code=201,
    summary="Duplicate a campaign",
    description="Copies the settings into a new draft. Counts towards the monthly limit.",
    response_model=CampaignResponse,
    responses=errors(*OWNED, "PLAN_LIMIT"),
)
async def duplicate(campaign_id: uuid.UUID, user: CurrentUser, db: DB) -> CampaignResponse:
    campaign = await campaigns_service.duplicate_campaign(db, user.id, campaign_id)
    return CampaignResponse.model_validate(campaign)


@router.get(
    "/{campaign_id}/calendar",
    summary="Get the content calendar",
    description="The campaign, current strategy and ordered posts with content, platform "
    "variants and scores.",
    response_model=CalendarResponse,
    responses=errors(*OWNED),
)
async def calendar(campaign_id: uuid.UUID, user: CurrentUser, db: DB) -> CalendarResponse:
    view = await campaigns_service.calendar_view(db, user.id, campaign_id)
    return CalendarResponse(
        campaign=CampaignResponse.model_validate(view.campaign),
        strategy=StrategyResponse.model_validate(view.strategy) if view.strategy else None,
        posts=[post_response(p) for p in view.posts],
    )


@router.get(
    "/{campaign_id}/strategy",
    summary="Get the strategy",
    description="The current strategy version.",
    response_model=StrategyResponse,
    responses=errors(*OWNED),
)
async def get_strategy(campaign_id: uuid.UUID, user: CurrentUser, db: DB) -> StrategyResponse:
    row = await strategy_service.get_current(db, user.id, campaign_id)
    return StrategyResponse.model_validate(row)


@router.patch(
    "/{campaign_id}/strategy",
    summary="Edit the strategy",
    description="Saves the full strategy as a new version authored by you.",
    response_model=StrategyResponse,
    responses=errors(*OWNED, "CONFLICT"),
)
async def patch_strategy(
    campaign_id: uuid.UUID, body: StrategyUpdate, user: CurrentUser, db: DB
) -> StrategyResponse:
    row = await strategy_service.user_update(
        db, user.id, campaign_id, body.data.model_dump(mode="json")
    )
    return StrategyResponse.model_validate(row)


@router.get(
    "/{campaign_id}/strategy/versions",
    summary="List strategy versions",
    description="Newest first.",
    response_model=StrategyVersionPage,
    responses=errors(*OWNED),
)
async def strategy_versions(
    campaign_id: uuid.UUID,
    user: CurrentUser,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
) -> StrategyVersionPage:
    page = await strategy_service.list_versions(
        db, user.id, campaign_id, cursor=cursor, limit=limit
    )
    return StrategyVersionPage(
        items=[StrategyResponse.model_validate(r) for r in page.items],
        next_cursor=page.next_cursor,
    )


@router.post(
    "/{campaign_id}/strategy/restore/{version}",
    summary="Restore a strategy version",
    description="Copies an old version into a new current version.",
    response_model=StrategyResponse,
    responses=errors(*OWNED, "CONFLICT"),
)
async def restore_strategy(
    campaign_id: uuid.UUID, version: int, user: CurrentUser, db: DB
) -> StrategyResponse:
    row = await strategy_service.restore(db, user.id, campaign_id, version)
    return StrategyResponse.model_validate(row)


@router.post(
    "/{campaign_id}/strategy/regenerate",
    status_code=202,
    summary="Regenerate the strategy",
    description="Queues a new AI strategy version; the calendar is left as it is.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=[Depends(generate_rate_limit)],
)
async def regenerate_strategy(
    campaign_id: uuid.UUID,
    user: VerifiedUser,
    resources: Res,
    db: DB,
    body: RegenerateStrategyRequest | None = None,
) -> JobAccepted:
    job = await strategy_service.request_regeneration(
        resources, db, user.id, campaign_id, body.instructions if body else None
    )
    return job_accepted(job)
