"""Hand work to Celery. Services depend on the `Dispatcher` protocol, not on Celery."""

from __future__ import annotations

import asyncio
import uuid
from typing import Protocol

from app.models.enums import JobType

QUEUE_BY_JOB_TYPE: dict[JobType, str] = {
    JobType.campaign: "generation",
    JobType.strategy: "interactive",
    JobType.post: "interactive",
    JobType.ai_edit: "interactive",
    JobType.variants: "interactive",
    JobType.autofill: "default",
    JobType.voice_ingest: "default",
    JobType.export: "default",
    JobType.image: "media",
}


class Dispatcher(Protocol):
    async def enqueue_job(self, job_id: uuid.UUID, job_type: JobType) -> str:
        """Queue a generation job and return the broker task id."""
        ...

    async def enqueue_account_purge(self, user_id: uuid.UUID) -> None: ...


class CeleryDispatcher:
    async def enqueue_job(self, job_id: uuid.UUID, job_type: JobType) -> str:
        from app.workers.celery_app import celery_app

        name = "jobs.run_campaign" if job_type == JobType.campaign else "jobs.run"
        task_id = str(uuid.uuid4())
        await asyncio.to_thread(
            celery_app.send_task,
            name,
            args=[str(job_id)],
            queue=QUEUE_BY_JOB_TYPE[job_type],
            task_id=task_id,
        )
        return task_id

    async def enqueue_account_purge(self, user_id: uuid.UUID) -> None:
        from app.workers.celery_app import celery_app

        await asyncio.to_thread(
            celery_app.send_task, "account.purge", args=[str(user_id)], queue="default"
        )
