from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.v1.common import LISTING, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import page_of
from app.core.deps import DB, CurrentUser
from app.models.enums import Objective
from app.schemas.api.billing import TemplateCreate, TemplateResponse
from app.schemas.api.common import PageResponse
from app.services import templates as templates_service

router = APIRouter(tags=["templates"])


@router.get(
    "/templates",
    summary="List templates",
    description="Global templates plus your own. Filter by objective.",
    response_model=PageResponse[TemplateResponse],
    responses=errors(*LISTING),
)
async def list_templates(
    user: CurrentUser,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
    objective: Objective | None = None,
) -> PageResponse[TemplateResponse]:
    page = await templates_service.list_templates(
        db, user.id, cursor=cursor, limit=limit, objective=objective
    )
    return page_of(page, TemplateResponse)


@router.post(
    "/campaigns/{campaign_id}/save-as-template",
    status_code=201,
    summary="Save a campaign as a template",
    description="Stores the reusable settings and content pillars.",
    response_model=TemplateResponse,
    responses=errors(*OWNED),
)
async def save_as_template(
    campaign_id: uuid.UUID, body: TemplateCreate, user: CurrentUser, db: DB
) -> TemplateResponse:
    template = await templates_service.save_from_campaign(db, user.id, campaign_id, body.name)
    return TemplateResponse.model_validate(template)
