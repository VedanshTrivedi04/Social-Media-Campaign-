"""Profile, usage and account deletion (DPDP erasure)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.models import CreditLedger, User
from app.repositories import assets as assets_repo
from app.repositories import billing as billing_repo
from app.repositories import jobs as jobs_repo
from app.repositories import users as users_repo
from app.repositories.pagination import Page
from app.services import credits, jobs

log = structlog.get_logger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def month_start(now: datetime | None = None) -> datetime:
    local = (now or datetime.now(UTC)).astimezone(IST)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


@dataclass
class Usage:
    user: User
    ledger: Page[CreditLedger]
    input_tokens: int
    output_tokens: int
    cost_usd: float


async def update_me(db: AsyncSession, user: User, changes: dict[str, Any]) -> User:
    for key, value in changes.items():
        setattr(user, key, value)
    await db.commit()
    return user


async def usage(db: AsyncSession, user: User, *, cursor: str | None, limit: int) -> Usage:
    ledger = await users_repo.list_ledger(db, user.id, cursor=cursor, limit=limit)
    inputs, outputs, cost = await users_repo.token_usage_since(db, user.id, month_start())
    return Usage(user, ledger, inputs, outputs, cost)


async def delete_account(
    resources: Resources, db: AsyncSession, user_id: uuid.UUID, ip: str
) -> None:
    """Soft delete now (access ends immediately); data and files are purged by a worker."""
    for job in await jobs_repo.active_jobs_for_user(db, user_id):
        await jobs.cancel_now(resources, db, user_id, job.id)
    user = await credits.lock(db, user_id)
    users_repo.add_audit(db, user_id, "account_delete", "user", user_id, ip=ip)
    user.deleted_at = datetime.now(UTC)
    # Free the address for re-registration and drop the directly identifying fields.
    user.email = f"deleted-{user_id}@deleted.invalid"
    user.name = "Deleted user"
    user.password_hash = None
    user.google_sub = None
    await users_repo.revoke_all_refresh_tokens(db, user_id)
    await db.commit()
    try:
        await resources.dispatcher.enqueue_account_purge(user_id)
    except Exception as exc:
        # The daily maintenance task retries any account that is still unpurged.
        log.error("purge_enqueue_failed", error_type=type(exc).__name__)


async def purge_account(resources: Resources, user_id: uuid.UUID) -> bool:
    """Idempotent. Raises if a file or the subscription cannot be removed, to be retried."""
    async with resources.sessions() as db:
        user = await db.get(User, user_id)
        if user is None or user.deleted_at is None or user.purged_at is not None:
            return False
        subscriptions = await billing_repo.open_subscriptions(db, user_id)
        keys = await assets_repo.storage_keys(db, user_id)
    for subscription in subscriptions:
        # Stop billing before the local record disappears.
        await resources.razorpay.cancel_subscription(
            subscription.razorpay_subscription_id, at_cycle_end=False
        )
    for key in keys:
        await resources.storage.delete(key)
    async with resources.sessions() as db:
        await users_repo.purge_user_data(db, user_id)
        user = await db.get(User, user_id)
        if user is not None:
            user.credits_balance = 0
            user.purged_at = datetime.now(UTC)
        await db.commit()
    return True
