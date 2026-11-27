from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PaymentEvent, Plan, Subscription
from app.models.enums import PlanCode, SubscriptionStatus

OPEN_STATUSES = (
    SubscriptionStatus.created,
    SubscriptionStatus.authenticated,
    SubscriptionStatus.active,
    SubscriptionStatus.pending,
    SubscriptionStatus.halted,
    SubscriptionStatus.paused,
)


async def list_plans(db: AsyncSession) -> list[Plan]:
    return list((await db.scalars(select(Plan).order_by(Plan.price_inr))).all())


async def get_plan_by_code(db: AsyncSession, code: PlanCode) -> Plan | None:
    return await db.scalar(select(Plan).where(Plan.code == code))


async def get_plan(db: AsyncSession, plan_id: uuid.UUID) -> Plan | None:
    return await db.get(Plan, plan_id)


async def open_subscriptions(db: AsyncSession, user_id: uuid.UUID) -> list[Subscription]:
    stmt = (
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status.in_(OPEN_STATUSES))
        .order_by(Subscription.created_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def lock_subscription_by_razorpay_id(
    db: AsyncSession, razorpay_subscription_id: str
) -> Subscription | None:
    """Webhook path: Razorpay is authenticated by signature, so there is no current user."""
    stmt = (
        select(Subscription)
        .where(Subscription.razorpay_subscription_id == razorpay_subscription_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return await db.scalar(stmt)


async def claim_event(
    db: AsyncSession, event_id: str, event_type: str, payload: dict[str, Any]
) -> PaymentEvent | None:
    """Insert the event; return None if it was already stored.

    A concurrent duplicate blocks on the unique index until the first transaction ends.
    """
    stmt = (
        insert(PaymentEvent)
        .values(id=uuid.uuid4(), razorpay_event_id=event_id, type=event_type, payload=payload)
        .on_conflict_do_nothing(index_elements=["razorpay_event_id"])
        .returning(PaymentEvent.id)
    )
    new_id = await db.scalar(stmt)
    return await db.get(PaymentEvent, new_id) if new_id else None
