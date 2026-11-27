"""Job lifecycle: create and enqueue, settle exactly once, cancel."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import Conflict, GenerationFailed, NotFound
from app.models import GenerationJob, User
from app.models.enums import (
    TERMINAL_JOB_STATUSES,
    CampaignStatus,
    JobStatus,
    JobType,
)
from app.repositories import campaigns as campaigns_repo
from app.repositories import jobs as jobs_repo
from app.services import credits
from app.workers import progress

log = structlog.get_logger(__name__)

Guard = Callable[[User], Awaitable[None]]


async def create_job(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    job_type: JobType,
    *,
    campaign_id: uuid.UUID | None = None,
    post_id: uuid.UUID | None = None,
    params: dict[str, Any] | None = None,
    guard: Guard | None = None,
) -> GenerationJob:
    """Reserve credits, persist the job, then enqueue it.

    `guard` runs while the user row is locked, so "is a job already running?" checks
    cannot race with a second request from the same user.
    """
    user = await credits.lock(db, user_id)
    if guard:
        await guard(user)
    job = GenerationJob(
        id=uuid.uuid4(),
        user_id=user_id,
        campaign_id=campaign_id,
        post_id=post_id,
        type=job_type,
        status=JobStatus.queued,
        params=params or {},
        credits_cost=resources.settings.credit_cost(job_type.value),
    )
    await credits.reserve(db, user, job)
    db.add(job)
    await db.commit()
    try:
        task_id = await resources.dispatcher.enqueue_job(job.id, job_type)
    except Exception as exc:
        log.error("job_enqueue_failed", job_id=str(job.id), error_type=type(exc).__name__)
        await settle(
            db,
            user_id,
            job.id,
            JobStatus.failed,
            error={"code": "GENERATION_FAILED", "message": "The job could not be queued"},
        )
        raise GenerationFailed("The job could not be queued; no credits were charged") from exc
    job.celery_task_id = task_id
    await db.commit()
    return job


async def _apply_to_campaign(db: AsyncSession, job: GenerationJob, status: JobStatus) -> None:
    if job.type != JobType.campaign or job.campaign_id is None:
        return
    campaign = await campaigns_repo.get_campaign(db, job.user_id, job.campaign_id, lock=True)
    if campaign is None:
        return
    if status == JobStatus.succeeded:
        campaign.status = CampaignStatus.ready
        return
    partial = await campaigns_repo.current_strategy(db, job.user_id, campaign.id) is not None
    # A cancelled run that produced nothing leaves the campaign untouched.
    if status == JobStatus.cancelled and not partial:
        campaign.status = CampaignStatus.draft
    else:
        campaign.status = CampaignStatus.failed


async def settle(
    db: AsyncSession,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    status: JobStatus,
    *,
    result: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> bool:
    """Move a job to a terminal state once. Charges on success, refunds otherwise.

    Returns False if the job was already terminal (for example reaped or cancelled).
    """
    job = await jobs_repo.get_job(db, user_id, job_id, lock=True)
    if job is None or job.status in TERMINAL_JOB_STATUSES:
        await db.commit()
        return False
    job.status = status
    job.finished_at = datetime.now(UTC)
    job.error = error
    if result is not None:
        job.result = result
    if status == JobStatus.succeeded:
        job.progress = 100
        await credits.finalise(db, job)
    else:
        await credits.refund(db, job)
    await _apply_to_campaign(db, job, status)
    await db.commit()
    return True


async def get_job(db: AsyncSession, user_id: uuid.UUID, job_id: uuid.UUID) -> GenerationJob:
    job = await jobs_repo.get_job(db, user_id, job_id)
    if job is None:
        raise NotFound("job")
    return job


async def cancel_now(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, job_id: uuid.UUID
) -> None:
    """Cancel immediately, refunding. A worker still running it will notice and stop."""
    await progress.request_cancel(resources.redis, job_id)
    error = {"code": "CANCELLED", "message": "The job was cancelled"}
    if await settle(db, user_id, job_id, JobStatus.cancelled, error=error):
        await progress.publish(resources.redis, job_id, "error", error)


async def cancel_job(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, job_id: uuid.UUID
) -> GenerationJob:
    job = await get_job(db, user_id, job_id)
    if job.status in TERMINAL_JOB_STATUSES:
        raise Conflict(f"The job has already {job.status.value}")
    if job.status == JobStatus.queued:
        await cancel_now(resources, db, user_id, job_id)
    else:
        # The worker stops at its next checkpoint, then settles and refunds.
        await progress.request_cancel(resources.redis, job_id)
    return await get_job(db, user_id, job_id)
