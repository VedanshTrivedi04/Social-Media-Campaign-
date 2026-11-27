"""Razorpay subscriptions and the webhook that drives plans and credits."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import Conflict, NotFound, Unauthorized, ValidationFailed
from app.integrations.razorpay_client import verify_webhook_signature
from app.models import Plan, Subscription, User
from app.models.enums import PlanCode, SubscriptionStatus
from app.repositories import billing as billing_repo
from app.repositories import users as users_repo
from app.services import credits
from app.services.auth import add_month

log = structlog.get_logger(__name__)

WebhookOutcome = Literal["processed", "duplicate", "ignored"]
GRANTING_EVENTS = ("subscription.activated", "subscription.charged", "subscription.resumed")
ENDING_EVENTS = {
    "subscription.cancelled": SubscriptionStatus.cancelled,
    "subscription.completed": SubscriptionStatus.completed,
    "subscription.expired": SubscriptionStatus.expired,
    "subscription.halted": SubscriptionStatus.halted,
}
STATUS_ONLY_EVENTS = {
    "subscription.authenticated": SubscriptionStatus.authenticated,
    "subscription.pending": SubscriptionStatus.pending,
    "subscription.paused": SubscriptionStatus.paused,
}
FINAL_STATUSES = (
    SubscriptionStatus.cancelled,
    SubscriptionStatus.completed,
    SubscriptionStatus.expired,
)


async def list_plans(db: AsyncSession) -> list[Plan]:
    return await billing_repo.list_plans(db)


def _razorpay_plan_id(resources: Resources, code: PlanCode) -> str:
    settings = resources.settings
    ids = {
        PlanCode.pro: settings.razorpay_plan_id_pro,
        PlanCode.agency: settings.razorpay_plan_id_agency,
    }
    plan_id = ids.get(code, "")
    if not plan_id:
        raise Conflict("Billing is not configured for this plan")
    return plan_id


async def subscribe(
    resources: Resources, db: AsyncSession, user: User, code: PlanCode
) -> tuple[Subscription, str | None]:
    plan = await billing_repo.get_plan_by_code(db, code)
    if plan is None or plan.price_inr <= 0:
        raise ValidationFailed("Choose a paid plan")
    razorpay_plan = _razorpay_plan_id(resources, code)
    for existing in await billing_repo.open_subscriptions(db, user.id):
        if existing.plan_id == plan.id and existing.status == SubscriptionStatus.active:
            raise Conflict(f"You are already subscribed to the {plan.name} plan")
    remote = await resources.razorpay.create_subscription(
        razorpay_plan,
        resources.settings.razorpay_total_billing_cycles,
        {"user_id": str(user.id), "plan_code": code.value},
    )
    subscription = Subscription(
        user_id=user.id,
        plan_id=plan.id,
        razorpay_subscription_id=str(remote["id"]),
        status=SubscriptionStatus.created,
    )
    db.add(subscription)
    users_repo.add_audit(db, user.id, "subscribe", "plan", plan.id, {"plan": code.value})
    await db.commit()
    return subscription, remote.get("short_url")


async def cancel(resources: Resources, db: AsyncSession, user: User) -> Subscription:
    """Cancel at the end of the paid period; the webhook performs the downgrade."""
    open_ones = await billing_repo.open_subscriptions(db, user.id)
    if not open_ones:
        raise NotFound("subscription")
    active = [s for s in open_ones if s.status == SubscriptionStatus.active]
    target = active[0] if active else open_ones[0]
    await resources.razorpay.cancel_subscription(
        target.razorpay_subscription_id, at_cycle_end=bool(active)
    )
    if not active:
        target.status = SubscriptionStatus.cancelled
    users_repo.add_audit(db, user.id, "subscription_cancel_requested", "subscription", target.id)
    await db.commit()
    return target


def _timestamp(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), UTC) if value else None


async def _change_plan(
    db: AsyncSession, user: User, plan: Plan, reason: str, *, balance: int
) -> None:
    previous = user.plan_id
    user.plan = plan
    user.plan_id = plan.id
    credits.set_balance(db, user, balance, reason)
    if previous != plan.id:
        users_repo.add_audit(db, user.id, "plan_change", "plan", plan.id, {"reason": reason})


async def _apply_grant(
    db: AsyncSession,
    subscription: Subscription,
    user: User,
    entity: dict[str, Any],
    event_type: str,
) -> list[str]:
    """Activate the plan. Returns other subscriptions that must now be cancelled."""
    plan = await billing_repo.get_plan(db, subscription.plan_id)
    if plan is None:
        return []
    period_end = _timestamp(entity.get("current_end"))
    previous_end = subscription.current_period_end
    new_period = period_end is not None and (previous_end is None or period_end > previous_end)
    subscription.status = SubscriptionStatus.active
    if new_period:
        subscription.current_period_end = period_end
    # `activated` and `charged` both arrive for one payment: grant once per plan or period.
    if user.plan_id != plan.id or new_period:
        await _change_plan(db, user, plan, event_type, balance=plan.monthly_credits)
        user.credits_reset_at = add_month(datetime.now(UTC))
    return [
        other.razorpay_subscription_id
        for other in await billing_repo.open_subscriptions(db, user.id)
        if other.id != subscription.id and other.status == SubscriptionStatus.active
    ]


async def _apply_end(
    db: AsyncSession, subscription: Subscription, user: User, status: SubscriptionStatus
) -> None:
    subscription.status = status
    await db.flush()
    others_active = any(
        s.status == SubscriptionStatus.active and s.id != subscription.id
        for s in await billing_repo.open_subscriptions(db, user.id)
    )
    if others_active or user.plan_id != subscription.plan_id:
        return  # an old or unused subscription ending does not affect the current plan
    free = await billing_repo.get_plan_by_code(db, PlanCode.free)
    if free is not None:
        balance = min(user.credits_balance, free.monthly_credits)
        await _change_plan(db, user, free, f"subscription.{status.value}", balance=balance)


async def handle_webhook(
    resources: Resources,
    db: AsyncSession,
    body: bytes,
    signature: str,
    event_id: str | None,
) -> WebhookOutcome:
    secret = resources.settings.razorpay_webhook_secret.get_secret_value()
    if not verify_webhook_signature(body, signature, secret):
        raise Unauthorized("Invalid webhook signature")
    try:
        payload = json.loads(body)
        event_type = str(payload["event"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValidationFailed("Malformed webhook payload") from exc
    # Razorpay sends a unique id header; the body hash covers deliveries without one.
    key = (event_id or hashlib.sha256(body).hexdigest())[:120]
    event = await billing_repo.claim_event(db, key, event_type[:80], payload)
    if event is None:
        await db.rollback()
        return "duplicate"
    # Everything below commits together with the event row; a failure rolls both back,
    # so Razorpay's retry is processed from scratch.
    outcome, to_cancel = await _process(db, payload, event_type)
    event.processed_at = datetime.now(UTC)
    await db.commit()
    for razorpay_id in to_cancel:
        try:
            await resources.razorpay.cancel_subscription(razorpay_id, at_cycle_end=False)
        except Exception as exc:
            log.error(
                "superseded_subscription_cancel_failed",
                subscription=razorpay_id,
                error_type=type(exc).__name__,
            )
    return outcome


async def _process(
    db: AsyncSession, payload: dict[str, Any], event_type: str
) -> tuple[WebhookOutcome, list[str]]:
    if event_type not in (*GRANTING_EVENTS, *ENDING_EVENTS, *STATUS_ONLY_EVENTS):
        return "ignored", []
    try:
        entity = payload["payload"]["subscription"]["entity"]
        razorpay_id = str(entity["id"])
    except (KeyError, TypeError) as exc:
        raise ValidationFailed("Webhook payload has no subscription") from exc
    found = await billing_repo.lock_subscription_by_razorpay_id(db, razorpay_id)
    if found is None:
        log.warning("webhook_unknown_subscription", event_type=event_type)
        return "ignored", []
    user_id: uuid.UUID = found.user_id
    user = await users_repo.lock_user(db, user_id)
    if user is None or user.deleted_at is not None:
        return "ignored", []
    event_time = _timestamp(payload.get("created_at"))
    stale = bool(event_time and found.last_event_at and event_time < found.last_event_at)
    if stale or (found.status in FINAL_STATUSES and event_type not in ENDING_EVENTS):
        return "ignored", []
    if event_time:
        found.last_event_at = event_time
    to_cancel: list[str] = []
    if event_type in GRANTING_EVENTS:
        to_cancel = await _apply_grant(db, found, user, entity, event_type)
    elif event_type in ENDING_EVENTS:
        await _apply_end(db, found, user, ENDING_EVENTS[event_type])
    else:
        found.status = STATUS_ONLY_EVENTS[event_type]
    return "processed", to_cancel
