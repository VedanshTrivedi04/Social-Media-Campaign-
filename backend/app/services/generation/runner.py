"""Executes one queued job and settles it. Safe to call again for the same job."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import structlog

from app.ai.client import LLMError
from app.ai.scraper import ScrapeError
from app.core.container import Resources
from app.core.errors import AppError
from app.models.enums import TERMINAL_JOB_STATUSES, JobStatus, JobType
from app.repositories import jobs as jobs_repo
from app.services import jobs as jobs_service
from app.services.generation import campaign, single
from app.services.generation.runtime import JobCancelled, JobContext, JobFailed
from app.workers import progress

log = structlog.get_logger(__name__)

Handler = Callable[[JobContext], Awaitable[dict[str, Any]]]
HANDLERS: dict[JobType, Handler] = {
    JobType.campaign: campaign.run,
    JobType.strategy: single.strategy,
    JobType.post: single.post,
    JobType.ai_edit: single.edit,
    JobType.variants: single.variants,
    JobType.image: single.image,
    JobType.autofill: single.autofill,
    JobType.voice_ingest: single.voice_ingest,
    JobType.export: single.export,
}


async def _start(resources: Resources, job_id: uuid.UUID) -> JobContext | None:
    async with resources.sessions() as db:
        found = await jobs_repo.get_job_for_worker(db, job_id)
        if found is None:
            return None
        job = await jobs_repo.get_job(db, found.user_id, job_id, lock=True)
        if job is None or job.status in TERMINAL_JOB_STATUSES:
            await db.commit()
            return None
        if job.status == JobStatus.queued:
            job.status = JobStatus.running
            job.started_at = datetime.now(UTC)
        await db.commit()
        return JobContext(
            resources=resources,
            id=job.id,
            user_id=job.user_id,
            type=job.type,
            params=dict(job.params),
            campaign_id=job.campaign_id,
            post_id=job.post_id,
        )


async def finish(
    resources: Resources,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    status: JobStatus,
    *,
    result: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> None:
    """Settle, then always publish the terminal event so no client is left waiting."""
    async with resources.sessions() as db:
        settled = await jobs_service.settle(db, user_id, job_id, status, result=result, error=error)
    if not settled:
        return
    if status == JobStatus.succeeded:
        await progress.publish(resources.redis, job_id, "done", {"result": result or {}})
    else:
        await progress.publish(resources.redis, job_id, "error", error or {})


def failure(message: str) -> dict[str, str]:
    return {"code": "GENERATION_FAILED", "message": message}


async def fail_job(resources: Resources, job_id: uuid.UUID, message: str) -> None:
    """Used when a task is killed from outside, for example by its time limit."""
    async with resources.sessions() as db:
        job = await jobs_repo.get_job_for_worker(db, job_id)
    if job is not None:
        await finish(resources, job.user_id, job_id, JobStatus.failed, error=failure(message))


async def run_job(resources: Resources, job_id: uuid.UUID) -> None:
    # A redelivered message must not run alongside the original.
    lock_key = f"job:{job_id}:lock"
    lock_ttl = resources.settings.campaign_hard_time_limit_sec + 30
    if not await resources.redis.set(lock_key, "1", nx=True, ex=lock_ttl):
        log.warning("job_already_running", job_id=str(job_id))
        return
    try:
        job = await _start(resources, job_id)
        if job is None:
            return
        structlog.contextvars.bind_contextvars(job_id=str(job.id), user_id=str(job.user_id))
        await _execute(resources, job)
    finally:
        await resources.redis.delete(lock_key)
        structlog.contextvars.unbind_contextvars("job_id", "user_id")


async def _execute(resources: Resources, job: JobContext) -> None:
    try:
        await job.checkpoint()
        result = await HANDLERS[job.type](job)
        await job.checkpoint()
    except JobCancelled:
        error = {"code": "CANCELLED", "message": "The job was cancelled"}
        await finish(resources, job.user_id, job.id, JobStatus.cancelled, error=error)
    except JobFailed as exc:
        await finish(
            resources,
            job.user_id,
            job.id,
            JobStatus.failed,
            result=exc.result,
            error=failure(str(exc)),
        )
    except ScrapeError as exc:
        await finish(resources, job.user_id, job.id, JobStatus.failed, error=failure(str(exc)))
    except AppError as exc:
        await finish(resources, job.user_id, job.id, JobStatus.failed, error=failure(exc.message))
    except LLMError as exc:
        log.error("job_llm_failure", error=str(exc)[:500])
        await finish(
            resources,
            job.user_id,
            job.id,
            JobStatus.failed,
            error=failure("The AI service could not complete this request. Please try again."),
        )
    except Exception as exc:
        log.error("job_crashed", error_type=type(exc).__name__, exc_info=exc)
        await finish(
            resources,
            job.user_id,
            job.id,
            JobStatus.failed,
            error=failure("Something went wrong while generating"),
        )
        raise
    else:
        await finish(resources, job.user_id, job.id, JobStatus.succeeded, result=result)
