from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from app.api.v1.common import OWNED, errors
from app.api.v1.presenters import job_accepted
from app.core.deps import DB, ClientIP, CurrentUser, Res
from app.schemas.api.common import JobAccepted
from app.services import exports as exports_service

router = APIRouter(prefix="/campaigns", tags=["exports"])


@router.get(
    "/{campaign_id}/export",
    summary="Export a campaign",
    description="CSV, XLSX, PDF or ICS download. A PDF that takes longer than 2 seconds "
    "returns 202 with a job id; the finished job has a download URL.",
    response_class=Response,
    response_model=None,
    responses={
        **errors(*OWNED, "CONFLICT", "GENERATION_FAILED"),
        200: {
            "description": "The file",
            "content": {
                "text/csv": {},
                "text/calendar": {},
                "application/pdf": {},
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
            },
        },
        202: {"model": JobAccepted, "description": "PDF is rendering in the background"},
    },
)
async def export(
    campaign_id: uuid.UUID,
    format: Literal["csv", "xlsx", "pdf", "ics"],
    user: CurrentUser,
    resources: Res,
    db: DB,
    ip: ClientIP,
) -> Response:
    result = await exports_service.export_campaign(resources, db, user.id, campaign_id, format, ip)
    if isinstance(result, exports_service.ExportFile):
        return Response(
            result.content,
            media_type=result.media_type,
            headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
        )
    return JSONResponse(job_accepted(result).model_dump(mode="json"), status_code=202)
