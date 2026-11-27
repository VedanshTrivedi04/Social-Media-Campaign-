from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse

from app.api.v1.common import OWNED, errors
from app.core.deps import DB, CurrentUser, Res, get_stream_user_id
from app.models import GenerationJob
from app.schemas.api.jobs import JobResponse
from app.services import job_stream, jobs

router = APIRouter(prefix="/jobs", tags=["jobs"])


async def _present(resources: Res, user_id: uuid.UUID, job: GenerationJob) -> JobResponse:
    response = JobResponse.model_validate(job)
    response.download_url = await job_stream.download_url(resources, user_id, job)
    return response


@router.get(
    "/{job_id}",
    summary="Get a job",
    description="Status, progress and result. Finished exports include a download URL.",
    response_model=JobResponse,
    responses=errors(*OWNED),
)
async def get_job(job_id: uuid.UUID, user: CurrentUser, resources: Res, db: DB) -> JobResponse:
    return await _present(resources, user.id, await jobs.get_job(db, user.id, job_id))


@router.get(
    "/{job_id}/stream",
    summary="Stream job progress",
    description="Server-sent events: `progress`, `partial`, then `done` or `error`, with a "
    "heartbeat comment every 15 s. Send `Last-Event-ID` to resume. Authenticate with the "
    "Authorization header (use fetch-based SSE).",
    response_class=StreamingResponse,
    response_model=None,
    responses={
        **errors(*OWNED),
        200: {"content": {"text/event-stream": {}}, "description": "Event stream"},
    },
)
async def stream(
    job_id: uuid.UUID,
    resources: Res,
    user_id: Annotated[uuid.UUID, Depends(get_stream_user_id)],
    last_event_id: Annotated[int | None, Header(alias="Last-Event-ID", ge=0)] = None,
) -> StreamingResponse:
    # Ownership is checked before the stream starts, so a stranger gets a normal 404.
    async with resources.sessions() as db:
        await jobs.get_job(db, user_id, job_id)
    return StreamingResponse(
        job_stream.stream_job(resources, user_id, job_id, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/{job_id}/cancel",
    summary="Cancel a job",
    description="Queued jobs stop at once; running jobs stop at the next step. Reserved "
    "credits are refunded.",
    response_model=JobResponse,
    responses=errors(*OWNED, "CONFLICT"),
)
async def cancel(job_id: uuid.UUID, user: CurrentUser, resources: Res, db: DB) -> JobResponse:
    job = await jobs.cancel_job(resources, db, user.id, job_id)
    return await _present(resources, user.id, job)
