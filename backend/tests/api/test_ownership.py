"""User B must get 404 (never 403, never 402) on every resource of user A.

The route table is checked against the application, so adding an endpoint with a path
parameter without adding it here fails the suite.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import func, select

from app.main import create_app
from app.models import Asset, Brand, CalendarPost, Campaign, GenerationJob, Template
from tests.conftest import Account, World
from tests.factories import CampaignPayload, CompetitorPayload, PersonaPayload, ProductPayload

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
STRATEGY_PLACEHOLDER = "__strategy__"

CHILD_ROUTES: dict[tuple[str, str], Any] = {}
for plural, payload in (
    ("personas", PersonaPayload),
    ("products", ProductPayload),
    ("competitors", CompetitorPayload),
):
    base = f"/brands/{{brand_id}}/{plural}"
    key = plural[:-1]
    CHILD_ROUTES |= {
        ("GET", base): None,
        ("POST", base): payload(),
        ("GET", f"{base}/{{item_id}}"): (key, None),
        ("PATCH", f"{base}/{{item_id}}"): (key, {"name": "Hijacked"}),
        ("DELETE", f"{base}/{{item_id}}"): (key, None),
    }

ROUTES: dict[tuple[str, str], Any] = {
    ("GET", "/brands/{brand_id}"): None,
    ("PATCH", "/brands/{brand_id}"): {"name": "Hijacked"},
    ("DELETE", "/brands/{brand_id}"): None,
    ("POST", "/brands/{brand_id}/voice-samples"): {"texts": ["a past post long enough"]},
    **CHILD_ROUTES,
    ("POST", "/assets/{asset_id}/confirm"): None,
    ("DELETE", "/assets/{asset_id}"): None,
    ("GET", "/campaigns/{campaign_id}"): None,
    ("PATCH", "/campaigns/{campaign_id}"): {"name": "Hijacked"},
    ("DELETE", "/campaigns/{campaign_id}"): None,
    ("POST", "/campaigns/{campaign_id}/generate"): None,
    ("POST", "/campaigns/{campaign_id}/duplicate"): None,
    ("GET", "/campaigns/{campaign_id}/calendar"): None,
    ("GET", "/campaigns/{campaign_id}/strategy"): None,
    ("PATCH", "/campaigns/{campaign_id}/strategy"): STRATEGY_PLACEHOLDER,
    ("GET", "/campaigns/{campaign_id}/strategy/versions"): None,
    ("POST", "/campaigns/{campaign_id}/strategy/restore/{version}"): None,
    ("POST", "/campaigns/{campaign_id}/strategy/regenerate"): {"instructions": "x"},
    ("GET", "/campaigns/{campaign_id}/export"): None,
    ("POST", "/campaigns/{campaign_id}/save-as-template"): {"name": "Stolen"},
    ("GET", "/posts/{post_id}"): None,
    ("PATCH", "/posts/{post_id}"): {"topic": "Hijacked"},
    ("POST", "/posts/{post_id}/regenerate"): {"field": "all"},
    ("POST", "/posts/{post_id}/ai-edit"): {"action": "shorter", "field": "captions"},
    ("POST", "/posts/{post_id}/variants"): {"platforms": ["facebook"]},
    ("POST", "/posts/{post_id}/image"): None,
    ("GET", "/posts/{post_id}/versions"): None,
    ("POST", "/posts/{post_id}/restore/{version}"): None,
    ("GET", "/jobs/{job_id}"): None,
    ("GET", "/jobs/{job_id}/stream"): None,
    ("POST", "/jobs/{job_id}/cancel"): None,
}


def test_every_resource_route_is_covered() -> None:
    """The application's own schema is the source of truth for what must be covered."""
    app_routes = {
        (method.upper(), path.removeprefix("/api/v1"))
        for path, operations in create_app().openapi()["paths"].items()
        for method in operations
        if "{" in path
    }
    assert app_routes == set(ROUTES)


async def owned_by_a(world: World) -> tuple[Account, dict[str, str], dict[str, Any]]:
    owner = await world.user("owner@example.com", plan="agency")
    result = await world.generated(owner)
    kit, campaign = result["kit"], result["campaign"]
    upload = (
        await world.call(
            "POST",
            "/assets/upload-url",
            owner,
            status=201,
            json={"kind": "logo", "mime": "image/png", "size": len(PNG)},
        )
    ).json()
    strategy = (await world.call("GET", f"/campaigns/{campaign['id']}/strategy", owner)).json()
    ids = {
        "brand_id": kit["brand"]["id"],
        "persona": kit["persona"]["id"],
        "product": kit["product"]["id"],
        "competitor": kit["competitor"]["id"],
        "asset_id": upload["asset_id"],
        "campaign_id": campaign["id"],
        "post_id": result["posts"][0]["id"],
        "job_id": result["job"]["id"],
        "version": "1",
    }
    return owner, ids, strategy["data"]


async def snapshot(world: World, owner: Account) -> list[int]:
    counts = []
    async with world.resources.sessions() as db:
        for model in (Brand, Campaign, Asset, Template, GenerationJob):
            stmt = select(func.count()).select_from(model).where(model.user_id == owner.id)
            counts.append(int(await db.scalar(stmt) or 0))
        counts.append(int(await db.scalar(select(func.count(CalendarPost.id))) or 0))
    return counts


@pytest.mark.parametrize("plan", ["agency", "free"])
async def test_other_user_gets_404_everywhere(world: World, plan: str) -> None:
    owner, ids, strategy = await owned_by_a(world)
    # A user with no credits must still see 404, not 402.
    stranger = await world.user("stranger@example.com", plan=plan, credits=0)
    before = await snapshot(world, owner)
    balance = await world.balance(owner)

    for (method, template), body in ROUTES.items():
        values = dict(ids)
        if isinstance(body, tuple):
            key, body = body
            values["item_id"] = ids[key]
        if body == STRATEGY_PLACEHOLDER:
            body = {"data": strategy}
        path = template.format(**values)
        if path.endswith("/export"):
            path += "?format=csv"
        response = await world.call(method, path, stranger, json=body)
        assert response.status_code == 404, (method, template, response.status_code, response.text)
        assert response.json()["error"]["code"] == "NOT_FOUND", (method, template)

    assert await snapshot(world, owner) == before
    assert await world.balance(owner) == balance
    assert not world.resources.dispatcher.jobs  # type: ignore[attr-defined]
    brand = (await world.call("GET", f"/brands/{ids['brand_id']}", owner, status=200)).json()
    assert brand["name"] != "Hijacked"
    post = (await world.call("GET", f"/posts/{ids['post_id']}", owner, status=200)).json()
    assert post["topic"] != "Hijacked"


async def test_listings_never_include_other_users_data(world: World) -> None:
    await owned_by_a(world)
    stranger = await world.user("stranger@example.com")
    for path in ("/brands", "/campaigns", "/assets"):
        body = (await world.call("GET", path, stranger, status=200)).json()
        assert body["items"] == [], path
    usage = (await world.call("GET", "/usage", stranger)).json()
    assert [e["reason"] for e in usage["ledger"]] == ["signup_grant"]
    assert usage["tokens_this_month"]["input_tokens"] == 0
    templates = (await world.call("GET", "/templates", stranger)).json()["items"]
    assert all(t["user_id"] is None for t in templates)


async def test_body_references_to_other_users_records_are_404(world: World) -> None:
    _, ids, _ = await owned_by_a(world)
    stranger = await world.user("stranger@example.com")
    kit = await world.brand_kit(stranger)
    own = {"brand_id": kit["brand"]["id"]}

    for overrides in (
        {"brand_id": ids["brand_id"]},
        {**own, "product_id": ids["product"]},
        {**own, "persona_ids": [ids["persona"]]},
    ):
        await world.call(
            "POST", "/campaigns", stranger, status=404, json=CampaignPayload(**overrides)
        )
    mine = await world.campaign(stranger, kit)
    for patch in ({"product_id": ids["product"]}, {"persona_ids": [ids["persona"]]}):
        await world.call("PATCH", f"/campaigns/{mine['id']}", stranger, status=404, json=patch)
    brand_path = f"/brands/{own['brand_id']}"
    await world.call(
        "PATCH", brand_path, stranger, status=404, json={"logo_asset_id": ids["asset_id"]}
    )
    await world.call(
        "POST",
        f"{brand_path}/products",
        stranger,
        status=404,
        json=ProductPayload(image_asset_ids=[ids["asset_id"]]),
    )
    await world.call(
        "POST",
        "/assets/upload-url",
        stranger,
        status=404,
        json={"kind": "logo", "mime": "image/png", "size": 10, "brand_id": ids["brand_id"]},
    )
    # A child id that exists, but under someone else's brand, is not reachable either.
    await world.call("GET", f"{brand_path}/personas/{ids['persona']}", stranger, status=404)


async def test_user_id_in_a_body_is_rejected(world: World) -> None:
    owner = await world.user("owner@example.com")
    victim = await world.user("victim@example.com")
    response = await world.call(
        "POST", "/brands", owner, status=422, json={"name": "X", "user_id": str(victim.id)}
    )
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_every_resource_route_requires_authentication(world: World) -> None:
    zero = "00000000-0000-0000-0000-000000000000"
    for method, template in ROUTES:
        path = template.format(
            brand_id=zero,
            item_id=zero,
            asset_id=zero,
            campaign_id=zero,
            post_id=zero,
            job_id=zero,
            version=1,
        )
        response = await world.call(method, f"{path}?format=csv", None, json={})
        assert response.status_code == 401, (method, template, response.status_code)
