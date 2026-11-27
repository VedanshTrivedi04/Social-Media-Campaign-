"""Credit accounting. Every balance change holds the user row lock and writes the ledger."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import CreditsExhausted, Unauthorized
from app.models import CreditLedger, GenerationJob, User
from app.repositories import users as users_repo


async def lock(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await users_repo.lock_user(db, user_id)
    if user is None or user.deleted_at is not None:
        raise Unauthorized("Account is not available")
    return user


def _entry(user: User, delta: int, reason: str, job_id: uuid.UUID | None) -> CreditLedger:
    return CreditLedger(
        user_id=user.id,
        delta=delta,
        reason=reason,
        job_id=job_id,
        balance_after=user.credits_balance,
    )


def set_balance(db: AsyncSession, user: User, balance: int, reason: str) -> None:
    """For plan grants and resets. `user` must already be locked (or newly created)."""
    delta = balance - user.credits_balance
    user.credits_balance = balance
    db.add(_entry(user, delta, reason, None))


async def reserve(db: AsyncSession, user: User, job: GenerationJob) -> None:
    """Hold the job's cost at enqueue time. `user` must be locked by the caller."""
    cost = job.credits_cost
    if cost <= 0:
        return
    if user.credits_balance < cost:
        raise CreditsExhausted(details={"required": cost, "balance": user.credits_balance})
    user.credits_balance -= cost
    db.add(_entry(user, -cost, f"reserve:{job.type.value}", job.id))


async def finalise(db: AsyncSession, job: GenerationJob) -> None:
    if job.credits_cost <= 0:
        return
    user = await users_repo.lock_user(db, job.user_id)
    if user is not None:
        job.credits_charged = True
        db.add(_entry(user, 0, f"charge:{job.type.value}", job.id))


async def refund(db: AsyncSession, job: GenerationJob) -> None:
    """Return a reservation. Only `jobs.settle` calls this, once per job."""
    if job.credits_cost <= 0 or job.credits_charged:
        return
    user = await users_repo.lock_user(db, job.user_id)
    if user is not None:
        user.credits_balance += job.credits_cost
        db.add(_entry(user, job.credits_cost, f"refund:{job.type.value}", job.id))
