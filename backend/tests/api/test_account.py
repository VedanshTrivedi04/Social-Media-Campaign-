"""/me, /usage and account deletion with background erasure."""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import (
    Asset,
    AuditLog,
    Brand,
    Campaign,
    CreditLedger,
    GenerationJob,
    LLMCall,
    Subscription,
    User,
)
from app.services import account as account_service
from app.services import maintenance
from tests.conftest import PASSWORD, World


async def test_profile_update(world: World) -> None:
    user = await world.user()
    body = (await world.call("PATCH", "/me", user, status=200, json={"name": "Asha R"})).json()
    assert body["name"] == "Asha R"
    await world.call("PATCH", "/me", user, status=422, json={"credits_balance": 999})
    await world.call("PATCH", "/me", user, status=422, json={"name": ""})
    same = (await world.call("PATCH", "/me", user, status=200, json={})).json()
    assert same["name"] == "Asha R"


async def test_usage_ledger_is_paginated(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    for _ in range(3):
        await world.run("/brands/autofill", user, {"url": kit["brand"]["website"]})

    seen: list[str] = []
    cursor = ""
    while True:
        page = (await world.call("GET", f"/usage?limit=2{cursor}", user, status=200)).json()
        assert len(page["ledger"]) <= 2
        seen += [e["id"] for e in page["ledger"]]
        if not page["next_cursor"]:
            break
        cursor = f"&cursor={page['next_cursor']}"
    assert len(seen) == len(set(seen)) == 7  # signup + 3 x (reserve, charge)
    assert page["credits_balance"] == 147
    await world.call("GET", "/usage?limit=101", user, status=422)
    await world.call("GET", "/usage?cursor=@@@", user, status=422)


async def test_delete_account_ends_access_and_purges_everything(world: World) -> None:
    user = await world.user("bye@example.com")
    result = await world.generated(user)
    png = b"\x89PNG\r\n\x1a\n" + b"1" * 20
    upload = (
        await world.call(
            "POST",
            "/assets/upload-url",
            user,
            status=201,
            json={"kind": "logo", "mime": "image/png", "size": len(png)},
        )
    ).json()
    storage = world.resources.storage
    storage.upload(f"uploads/{user.id}/{upload['asset_id']}", png, "image/png")  # type: ignore[attr-defined]
    await world.call("POST", f"/assets/{upload['asset_id']}/confirm", user, status=200)
    subscription = (
        await world.call(
            "POST", "/billing/subscribe", user, status=201, json={"plan_code": "agency"}
        )
    ).json()
    queued = await world.start(f"/posts/{result['posts'][0]['id']}/regenerate", user)

    await world.call("DELETE", "/me", user, status=200)

    await world.call("GET", "/me", user, status=401)
    await world.call(
        "POST", "/auth/login", status=401, json={"email": "bye@example.com", "password": PASSWORD}
    )
    dispatcher = world.resources.dispatcher
    assert dispatcher.purges == [user.id]  # type: ignore[attr-defined]
    async with world.resources.sessions() as db:
        job = await db.get(GenerationJob, __import__("uuid").UUID(queued))
        assert job is not None and job.status == "cancelled"

    assert await account_service.purge_account(world.resources, user.id) is True
    assert await account_service.purge_account(world.resources, user.id) is False

    assert storage.objects == {}  # type: ignore[attr-defined]
    cancelled = world.resources.razorpay.cancelled  # type: ignore[attr-defined]
    assert (subscription["subscription_id"], False) in cancelled
    async with world.resources.sessions() as db:
        for model in (Brand, Campaign, Asset, GenerationJob, LLMCall, Subscription, CreditLedger):
            assert await db.scalar(select(func.count()).select_from(model)) == 0, model.__name__
        row = await db.get(User, user.id)
        assert row is not None and row.deleted_at and row.purged_at
        assert row.email.endswith("@deleted.invalid") and row.password_hash is None
        audits = list(await db.scalars(select(AuditLog).where(AuditLog.user_id == user.id)))
        assert "account_delete" in {a.action for a in audits}
        assert all(a.ip is None and a.meta == {} for a in audits)

    # The address is free again.
    await world.call(
        "POST",
        "/auth/register",
        status=201,
        json={"email": "bye@example.com", "password": PASSWORD, "name": "Again"},
    )


async def test_failed_purge_is_retried_by_maintenance(world: World) -> None:
    user = await world.user()
    world.resources.dispatcher.fail = True  # type: ignore[attr-defined]
    await world.call("DELETE", "/me", user, status=200)

    async def broken(key: str) -> None:
        raise ConnectionError("storage down")

    await world.call("GET", "/me", user, status=401)
    async with world.resources.sessions() as db:
        db.add(
            Asset(
                user_id=user.id,
                kind="logo",
                storage_key="assets/x.png",
                mime="image/png",
                size_bytes=1,
                source="upload",
                is_confirmed=True,
            )
        )
        await db.commit()
    original = world.resources.storage.delete
    world.resources.storage.delete = broken  # type: ignore[method-assign]
    assert await maintenance.purge_deleted_accounts(world.resources) == 0
    world.resources.storage.delete = original  # type: ignore[method-assign]
    assert await maintenance.purge_deleted_accounts(world.resources) == 1
    assert await maintenance.purge_deleted_accounts(world.resources) == 0
