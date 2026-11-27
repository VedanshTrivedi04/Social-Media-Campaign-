"""Accounts, auth tokens, credit ledger and audit queries."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Asset,
    AuditLog,
    Brand,
    Campaign,
    CreditLedger,
    EmailToken,
    GenerationJob,
    LLMCall,
    RefreshToken,
    Subscription,
    Template,
    User,
)
from app.models.enums import EmailTokenPurpose
from app.repositories.pagination import Page, paginate


async def get_active(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))


async def get_by_google_sub(db: AsyncSession, sub: str) -> User | None:
    return await db.scalar(select(User).where(User.google_sub == sub, User.deleted_at.is_(None)))


async def lock_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    """SELECT ... FOR UPDATE. `populate_existing` discards any stale identity-map copy."""
    stmt = (
        select(User)
        .where(User.id == user_id)
        .with_for_update(of=User)
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def due_for_credit_reset(db: AsyncSession, now: datetime, limit: int) -> list[uuid.UUID]:
    paid = (
        select(Subscription.user_id)
        .where(Subscription.status == "active", Subscription.current_period_end > now)
        .scalar_subquery()
    )
    stmt = (
        select(User.id)
        .where(User.deleted_at.is_(None), User.credits_reset_at <= now, User.id.not_in(paid))
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())


async def pending_purge(db: AsyncSession, limit: int) -> list[uuid.UUID]:
    stmt = (
        select(User.id).where(User.deleted_at.is_not(None), User.purged_at.is_(None)).limit(limit)
    )
    return list((await db.scalars(stmt)).all())


# --- refresh tokens -----------------------------------------------------------------


async def lock_refresh_token(db: AsyncSession, token_hash: str) -> RefreshToken | None:
    stmt = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def revoke_family(db: AsyncSession, user_id: uuid.UUID, family_id: uuid.UUID) -> None:
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


# --- email tokens --------------------------------------------------------------------


async def lock_email_token(
    db: AsyncSession, token_hash: str, purpose: EmailTokenPurpose
) -> EmailToken | None:
    stmt = (
        select(EmailToken)
        .where(EmailToken.token_hash == token_hash, EmailToken.purpose == purpose)
        .with_for_update()
    )
    return await db.scalar(stmt)


async def invalidate_email_tokens(
    db: AsyncSession, user_id: uuid.UUID, purpose: EmailTokenPurpose
) -> None:
    await db.execute(
        update(EmailToken)
        .where(
            EmailToken.user_id == user_id,
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(UTC))
    )


async def delete_expired_tokens(db: AsyncSession, before: datetime) -> int:
    removed = 0
    for stmt in (
        delete(RefreshToken).where(RefreshToken.expires_at < before).returning(RefreshToken.id),
        delete(EmailToken)
        .where(or_(EmailToken.expires_at < before, EmailToken.used_at < before))
        .returning(EmailToken.id),
    ):
        removed += len((await db.execute(stmt)).all())
    return removed


# --- ledger, usage, audit ------------------------------------------------------------


async def list_ledger(
    db: AsyncSession, user_id: uuid.UUID, *, cursor: str | None, limit: int
) -> Page[CreditLedger]:
    stmt = select(CreditLedger).where(CreditLedger.user_id == user_id)
    return await paginate(db, stmt, CreditLedger, cursor=cursor, limit=limit)


async def token_usage_since(
    db: AsyncSession, user_id: uuid.UUID, since: datetime
) -> tuple[int, int, float]:
    stmt = (
        select(
            func.coalesce(func.sum(LLMCall.input_tokens), 0),
            func.coalesce(func.sum(LLMCall.output_tokens), 0),
            func.coalesce(func.sum(LLMCall.cost_usd), 0),
        )
        .join(GenerationJob, LLMCall.job_id == GenerationJob.id)
        .where(GenerationJob.user_id == user_id, LLMCall.created_at >= since)
    )
    row = (await db.execute(stmt)).one()
    return int(row[0]), int(row[1]), float(row[2])


def add_audit(
    db: AsyncSession,
    user_id: uuid.UUID,
    action: str,
    entity: str,
    entity_id: uuid.UUID | None = None,
    meta: dict[str, object] | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            meta=meta or {},
            ip=ip,
        )
    )


async def count_audit_since(
    db: AsyncSession, user_id: uuid.UUID, action: str, since: datetime
) -> int:
    stmt = select(func.count(AuditLog.id)).where(
        AuditLog.user_id == user_id, AuditLog.action == action, AuditLog.created_at >= since
    )
    return int(await db.scalar(stmt) or 0)


# --- account purge -------------------------------------------------------------------


async def purge_user_data(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Hard-delete everything the user owns. Child tables cascade from these parents."""
    for model in (
        GenerationJob,
        Asset,
        Campaign,
        Brand,
        Template,
        RefreshToken,
        EmailToken,
        Subscription,
        CreditLedger,
    ):
        await db.execute(delete(model).where(model.user_id == user_id))
    # The audit trail is retained, stripped of anything identifying.
    await db.execute(update(AuditLog).where(AuditLog.user_id == user_id).values(ip=None, meta={}))
