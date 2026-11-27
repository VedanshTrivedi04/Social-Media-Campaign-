"""Celery tasks: thin synchronous wrappers around async services.

Each task builds its own resources inside its own event loop (see `create_engine`).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded

from app.core.config import get_settings
from app.core.container import Resources, build_resources
from app.services import account, maintenance
from app.services.generation.runner import fail_job, run_job
from app.workers.celery_app import celery_app


def run_with_resources[T](work: Callable[[Resources], Awaitable[T]]) -> T:
    async def main() -> T:
        async with build_resources(get_settings(), pooled=False) as resources:
            return await work(resources)

    return asyncio.run(main())


def _execute(job_id: str) -> None:
    identifier = uuid.UUID(job_id)
    try:
        run_with_resources(lambda r: run_job(r, identifier))
    except SoftTimeLimitExceeded:
        # The event loop was torn down; settle in a fresh one so credits are refunded.
        async def settle(resources: Resources) -> None:
            await resources.redis.delete(f"job:{identifier}:lock")
            await fail_job(resources, identifier, "The job exceeded its time limit")

        run_with_resources(settle)


_settings = get_settings()


@celery_app.task(
    name="jobs.run_campaign",
    soft_time_limit=_settings.campaign_soft_time_limit_sec,
    time_limit=_settings.campaign_hard_time_limit_sec,
)
def run_campaign_task(job_id: str) -> None:
    _execute(job_id)


@celery_app.task(name="jobs.run")
def run_job_task(job_id: str) -> None:
    _execute(job_id)


@celery_app.task(name="account.purge", bind=True, max_retries=5)
def purge_account_task(self: Any, user_id: str) -> bool:
    try:
        return run_with_resources(lambda r: account.purge_account(r, uuid.UUID(user_id)))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60 * 2**self.request.retries) from exc


@celery_app.task(name="maintenance.reset_credits")
def reset_credits_task() -> int:
    return run_with_resources(maintenance.reset_monthly_credits)


@celery_app.task(name="maintenance.reap_jobs")
def reap_jobs_task() -> int:
    return run_with_resources(maintenance.reap_stuck_jobs)


@celery_app.task(name="maintenance.cleanup")
def cleanup_task() -> int:
    return run_with_resources(maintenance.cleanup_expired)


@celery_app.task(name="maintenance.purge_accounts")
def purge_accounts_task() -> int:
    return run_with_resources(maintenance.purge_deleted_accounts)
