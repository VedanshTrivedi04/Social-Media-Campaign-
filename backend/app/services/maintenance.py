"""Periodic work run by Celery beat."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import structlog

from app.core.container import Resources
from app.models.enums import JobStatus
from app.repositories import assets as assets_repo
from app.repositories import jobs as jobs_repo
from app.repositories import users as users_repo
from app.services import account, credits
from app.services.auth import add_month
from app.services.generation.runner import finish

log = structlog.get_logger(__name__)
BATCH = 500


async def reset_monthly_credits(resources: Resources, now: datetime | None = None) -> int:
    """Refill credits that are due. Paid subscribers refill from the Razorpay webhook."""
    moment = now or datetime.now(UTC)
    count = 0
    async with resources.sessions() as db:
        due = await users_repo.due_for_credit_reset(db, moment, BATCH)
    for user_id in due:
        async with resources.sessions() as db:
            user = await users_repo.lock_user(db, user_id)
            if user is None or user.deleted_at or user.credits_reset_at > moment:
                await db.commit()
                continue
            credits.set_balance(db, user, user.plan.monthly_credits, "monthly_reset")
            next_reset = user.credits_reset_at
            while next_reset <= moment:
                next_reset = add_month(next_reset)
            user.credits_reset_at = next_reset
            await db.commit()
            count += 1
    return count


async def reap_stuck_jobs(resources: Resources, now: datetime | None = None) -> int:
    """Fail and refund jobs that stopped making progress."""
    moment = now or datetime.now(UTC)
    settings = resources.settings
    async with resources.sessions() as db:
        stuck = await jobs_repo.stuck_jobs(
            db,
            running_before=moment - timedelta(minutes=settings.stuck_job_minutes),
            queued_before=moment - timedelta(minutes=settings.stale_queued_job_minutes),
        )
    for job_id, user_id in stuck:
        error = {"code": "GENERATION_FAILED", "message": "The job timed out. No credits charged."}
        await finish(resources, user_id, job_id, JobStatus.failed, error=error)
        log.warning("job_reaped", job_id=str(job_id))
    return len(stuck)


async def cleanup_expired(resources: Resources, now: datetime | None = None) -> int:
    """Remove expired tokens (kept a week for reuse detection) and abandoned uploads."""
    moment = now or datetime.now(UTC)
    async with resources.sessions() as db:
        removed = await users_repo.delete_expired_tokens(db, moment - timedelta(days=7))
        await db.commit()
    async with resources.sessions() as db:
        for asset in await assets_repo.stale_unconfirmed(db, moment - timedelta(days=1)):
            try:
                await resources.storage.delete(asset.storage_key)
            except Exception as exc:
                log.warning("stale_upload_delete_failed", error_type=type(exc).__name__)
                continue
            await db.delete(asset)
            removed += 1
        await db.commit()
    return removed


async def purge_deleted_accounts(resources: Resources) -> int:
    """Retry erasure for any deleted account whose purge did not complete."""
    async with resources.sessions() as db:
        pending = await users_repo.pending_purge(db, BATCH)
    purged = 0
    for user_id in pending:
        try:
            purged += int(await account.purge_account(resources, user_id))
        except Exception as exc:
            log.error("purge_failed", user_id=str(user_id), error_type=type(exc).__name__)
    return purged
