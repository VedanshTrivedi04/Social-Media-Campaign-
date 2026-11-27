"""Razorpay subscribe, cancel and an idempotent, order-tolerant webhook."""

from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import func, select

from app.integrations.razorpay_client import sign_webhook
from app.models import AuditLog, CreditLedger, PaymentEvent
from tests.conftest import Account, World

SECRET = "whsec_test"
NOW = int(time.time())
MONTH = 30 * 86400


def event(
    kind: str, subscription_id: str, *, at: int = NOW, period_end: int = NOW + MONTH
) -> bytes:
    return json.dumps(
        {
            "event": kind,
            "created_at": at,
            "payload": {
                "subscription": {"entity": {"id": subscription_id, "current_end": period_end}}
            },
        }
    ).encode()


async def deliver(
    world: World, body: bytes, event_id: str, *, status: int = 200, signature: str | None = None
) -> Any:
    response = await world.call(
        "POST",
        "/billing/webhook",
        status=status,
        content=body,
        headers={
            "X-Razorpay-Signature": signature or sign_webhook(body, SECRET),
            "X-Razorpay-Event-Id": event_id,
        },
    )
    return response.json()


async def subscribe(world: World, user: Account, plan: str = "pro") -> str:
    response = await world.call(
        "POST", "/billing/subscribe", user, status=201, json={"plan_code": plan}
    )
    body = response.json()
    assert body["razorpay_key_id"] == "rzp_test_key" and body["short_url"]
    assert body["status"] == "created"
    subscription_id: str = body["subscription_id"]
    return subscription_id


async def me(world: World, user: Account) -> tuple[str, int]:
    body = (await world.call("GET", "/me", user, status=200)).json()
    return body["plan"]["code"], body["credits_balance"]


async def test_plans_are_public(world: World) -> None:
    plans = (await world.call("GET", "/plans", status=200)).json()
    assert [p["code"] for p in plans] == ["free", "pro", "agency"]


async def test_webhook_upgrades_plan_exactly_once(world: World) -> None:
    user = await world.user(plan="free", credits=3)
    sub = await subscribe(world, user)
    assert await me(world, user) == ("free", 3)  # nothing changes until payment
    body = event("subscription.activated", sub)

    assert await deliver(world, body, "evt_1") == {"status": "processed"}
    assert await me(world, user) == ("pro", 150)

    async with world.resources.sessions() as db:
        record = await world.get_user(user)
        record.credits_balance = 100  # the user spends some credits
        await db.merge(record)
        await db.commit()
    assert await deliver(world, body, "evt_1") == {"status": "duplicate"}
    # `charged` for the same billing period must not grant a second time.
    await deliver(world, event("subscription.charged", sub), "evt_2")
    assert await me(world, user) == ("pro", 100)

    renewal = event("subscription.charged", sub, at=NOW + MONTH, period_end=NOW + 2 * MONTH)
    await deliver(world, renewal, "evt_3")
    assert await me(world, user) == ("pro", 150)

    async with world.resources.sessions() as db:
        assert await db.scalar(select(func.count(PaymentEvent.id))) == 3
        events = list(await db.scalars(select(PaymentEvent)))
        assert all(e.processed_at for e in events)
        changes = await db.scalar(
            select(func.count(AuditLog.id)).where(AuditLog.action == "plan_change")
        )
        assert changes == 1
        reasons = list(
            await db.scalars(select(CreditLedger.reason).where(CreditLedger.user_id == user.id))
        )
        assert reasons.count("subscription.activated") == 1


async def test_duplicate_without_event_id_header_uses_body_hash(world: World) -> None:
    user = await world.user(plan="free")
    sub = await subscribe(world, user)
    body = event("subscription.activated", sub)
    headers = {"X-Razorpay-Signature": sign_webhook(body, SECRET)}
    first = await world.call("POST", "/billing/webhook", content=body, headers=headers)
    second = await world.call("POST", "/billing/webhook", content=body, headers=headers)
    assert (first.json()["status"], second.json()["status"]) == ("processed", "duplicate")


async def test_webhook_signature_and_payload_checks(world: World) -> None:
    user = await world.user(plan="free")
    sub = await subscribe(world, user)
    body = event("subscription.activated", sub)
    await deliver(world, body, "evt_x", status=401, signature="0" * 64)
    await deliver(world, body + b" ", "evt_x", status=401, signature=sign_webhook(body, SECRET))
    await world.call("POST", "/billing/webhook", status=401, content=body)
    await deliver(world, b"not json", "evt_y", status=422)
    await deliver(world, b'{"event": "subscription.charged"}', "evt_z", status=422)
    assert await me(world, user) == ("free", 20)
    async with world.resources.sessions() as db:
        assert await db.scalar(select(func.count(PaymentEvent.id))) == 0  # rolled back
    assert await deliver(world, body, "evt_x") == {"status": "processed"}


async def test_unknown_and_irrelevant_events_are_ignored(world: World) -> None:
    assert await deliver(world, event("payment.captured", "sub_none"), "a") == {"status": "ignored"}
    assert await deliver(world, event("subscription.charged", "sub_none"), "b") == {
        "status": "ignored"
    }


async def test_cancel_downgrades_only_when_razorpay_confirms(world: World) -> None:
    user = await world.user(plan="free")
    await world.call("POST", "/billing/cancel", user, status=404)
    sub = await subscribe(world, user)
    await deliver(world, event("subscription.activated", sub), "1")

    response = (await world.call("POST", "/billing/cancel", user, status=200)).json()
    assert response["subscription_id"] == sub
    assert world.resources.razorpay.cancelled == [(sub, True)]  # type: ignore[attr-defined]
    assert await me(world, user) == ("pro", 150)

    await deliver(world, event("subscription.cancelled", sub, at=NOW + 5), "2")
    assert await me(world, user) == ("free", 20)
    # A late `charged` for a cancelled subscription cannot resurrect it.
    late = event("subscription.charged", sub, at=NOW + 1, period_end=NOW + 3 * MONTH)
    assert await deliver(world, late, "3") == {"status": "ignored"}
    assert await me(world, user) == ("free", 20)


async def test_status_events_and_halt(world: World) -> None:
    user = await world.user(plan="free")
    sub = await subscribe(world, user)
    await deliver(world, event("subscription.authenticated", sub), "1")
    await deliver(world, event("subscription.activated", sub, at=NOW + 1), "2")
    await deliver(world, event("subscription.pending", sub, at=NOW + 2), "3")
    assert (await me(world, user))[0] == "pro"
    await deliver(world, event("subscription.halted", sub, at=NOW + 3), "4")
    assert (await me(world, user))[0] == "free"


async def test_upgrade_cancels_the_superseded_subscription(world: World) -> None:
    user = await world.user(plan="free")
    pro = await subscribe(world, user, "pro")
    await deliver(world, event("subscription.activated", pro), "1")
    await world.call("POST", "/billing/subscribe", user, status=409, json={"plan_code": "pro"})
    agency = await subscribe(world, user, "agency")
    await deliver(world, event("subscription.activated", agency, at=NOW + 1), "2")

    assert world.resources.razorpay.cancelled == [(pro, False)]  # type: ignore[attr-defined]
    assert await me(world, user) == ("agency", 600)
    await deliver(world, event("subscription.cancelled", pro, at=NOW + 2), "3")
    assert await me(world, user) == ("agency", 600)


async def test_cancel_unpaid_subscription(world: World) -> None:
    user = await world.user(plan="free")
    sub = await subscribe(world, user)
    response = (await world.call("POST", "/billing/cancel", user, status=200)).json()
    assert response["status"] == "cancelled"
    assert world.resources.razorpay.cancelled == [(sub, False)]  # type: ignore[attr-defined]


async def test_subscribe_validation(world: World) -> None:
    user = await world.user(plan="free")
    await world.call("POST", "/billing/subscribe", user, status=422, json={"plan_code": "free"})
    world.resources.settings.razorpay_plan_id_pro = ""
    await world.call("POST", "/billing/subscribe", user, status=409, json={"plan_code": "pro"})
    unverified = await world.user("new@example.com", verified=False)
    await world.call(
        "POST", "/billing/subscribe", unverified, status=403, json={"plan_code": "pro"}
    )
