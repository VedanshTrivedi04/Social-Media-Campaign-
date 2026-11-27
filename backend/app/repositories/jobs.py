from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CalendarPost, GenerationJob
from app.models.enums import ACTIVE_JOB_STATUSES, JobStatus, JobType


async def get_job(
    db: AsyncSession, user_id: uuid.UUID, job_id: uuid.UUID, *, lock: bool = False
) -> GenerationJob | None:
    stmt = select(GenerationJob).where(GenerationJob.id == job_id, GenerationJob.user_id == user_id)
    stmt = stmt.execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update()
    return await db.scalar(stmt)


async def get_job_for_worker(db: AsyncSession, job_id: uuid.UUID) -> GenerationJob | None:
    """Worker entry point only: the job id comes from our own queue, not from a request."""
    return await db.scalar(
        select(GenerationJob)
        .where(GenerationJob.id == job_id)
        .execution_options(populate_existing=True)
    )


async def active_job_for_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, types: tuple[JobType, ...]
) -> GenerationJob | None:
    stmt = (
        select(GenerationJob)
        .where(
            GenerationJob.user_id == user_id,
            GenerationJob.campaign_id == campaign_id,
            GenerationJob.type.in_(types),
            GenerationJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .limit(1)
    )
    return await db.scalar(stmt)


async def active_jobs_touching_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID
) -> list[GenerationJob]:
    post_ids = select(CalendarPost.id).where(CalendarPost.campaign_id == campaign_id)
    stmt = select(GenerationJob).where(
        GenerationJob.user_id == user_id,
        or_(GenerationJob.campaign_id == campaign_id, GenerationJob.post_id.in_(post_ids)),
        GenerationJob.status.in_(ACTIVE_JOB_STATUSES),
    )
    return list((await db.scalars(stmt)).all())


async def active_job_for_post(
    db: AsyncSession, user_id: uuid.UUID, post_id: uuid.UUID
) -> GenerationJob | None:
    stmt = (
        select(GenerationJob)
        .where(
            GenerationJob.user_id == user_id,
            GenerationJob.post_id == post_id,
            GenerationJob.status.in_(ACTIVE_JOB_STATUSES),
        )
        .limit(1)
    )
    return await db.scalar(stmt)


async def active_jobs_for_user(db: AsyncSession, user_id: uuid.UUID) -> list[GenerationJob]:
    stmt = select(GenerationJob).where(
        GenerationJob.user_id == user_id, GenerationJob.status.in_(ACTIVE_JOB_STATUSES)
    )
    return list((await db.scalars(stmt)).all())


async def stuck_jobs(
    db: AsyncSession, *, running_before: datetime, queued_before: datetime
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Maintenance only (all users). Returns `(job_id, user_id)` pairs."""
    stmt = select(GenerationJob.id, GenerationJob.user_id).where(
        or_(
            and_(
                GenerationJob.status == JobStatus.running,
                GenerationJob.started_at < running_before,
            ),
            and_(
                GenerationJob.status == JobStatus.queued,
                GenerationJob.created_at < queued_before,
            ),
        )
    )
    return [(row[0], row[1]) for row in (await db.execute(stmt)).all()]
