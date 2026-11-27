from __future__ import annotations

from datetime import date, timedelta

import pytest

from tests.conftest import World
from tests.factories import CampaignPayload


async def test_campaign_crud_filters_and_pagination(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    first = await world.campaign(user, kit)
    second = await world.campaign(user, kit)
    assert first["status"] == "draft" and first["duration_days"] == 15

    page = (await world.call("GET", "/campaigns?limit=1", user, status=200)).json()
    assert page["items"][0]["id"] == second["id"]
    rest = (
        await world.call("GET", f"/campaigns?limit=1&cursor={page['next_cursor']}", user)
    ).json()
    assert rest["items"][0]["id"] == first["id"] and rest["next_cursor"] is None
    query = f"/campaigns?brand_id={kit['brand']['id']}&status=ready"
    assert (await world.call("GET", query, user)).json()["items"] == []

    path = f"/campaigns/{first['id']}"
    patched = await world.call(
        "PATCH", path, user, status=200, json={"name": "Renamed", "key_offer": None}
    )
    assert (patched.json()["name"], patched.json()["key_offer"]) == ("Renamed", None)
    await world.call("PATCH", path, user, status=409, json={"status": "active"})
    await world.call("DELETE", path, user, status=204)
    await world.call("GET", path, user, status=404)


@pytest.mark.parametrize(
    "overrides",
    [
        {"objective": "world_domination"},
        {"platforms": []},
        {"platforms": ["myspace"]},
        {"duration_days": 30},
        {"budget_inr": -5},
        {"start_date": "tomorrow"},
        {"languages": ["klingon"]},
    ],
)
async def test_campaign_validation(world: World, overrides: dict[str, object]) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    body = CampaignPayload(brand_id=kit["brand"]["id"]) | overrides
    await world.call("POST", "/campaigns", user, status=422, json=body)


async def test_monthly_limit_survives_deletion_and_covers_duplicates(world: World) -> None:
    user = await world.user(plan="free")
    kit = await world.brand_kit(user)
    first = await world.campaign(user, kit)
    await world.call("DELETE", f"/campaigns/{first['id']}", user, status=204)
    second = await world.campaign(user, kit)

    body = CampaignPayload(brand_id=kit["brand"]["id"])
    response = await world.call("POST", "/campaigns", user, status=402, json=body)
    assert response.json()["error"]["code"] == "PLAN_LIMIT"
    await world.call("POST", f"/campaigns/{second['id']}/duplicate", user, status=402)


async def test_duplicate_copies_settings_only(world: World) -> None:
    user = await world.user()
    source = (await world.generated(user))["campaign"]
    copy = (
        await world.call("POST", f"/campaigns/{source['id']}/duplicate", user, status=201)
    ).json()
    assert copy["status"] == "draft" and copy["name"].endswith("(copy)")
    assert copy["platforms"] == source["platforms"] and copy["id"] != source["id"]
    assert (await world.calendar(user, copy["id"]))["posts"] == []


async def test_edits_after_generation(world: World) -> None:
    user = await world.user()
    campaign = (await world.generated(user))["campaign"]
    path = f"/campaigns/{campaign['id']}"

    locked = await world.call("PATCH", path, user, status=409, json={"platforms": ["x"]})
    assert locked.json()["error"]["details"] == {"fields": ["platforms"]}
    await world.call("PATCH", path, user, status=200, json={"status": "active"})
    moved = date.fromisoformat(campaign["start_date"]) + timedelta(days=7)
    await world.call("PATCH", path, user, status=200, json={"start_date": moved.isoformat()})
    posts = (await world.calendar(user, campaign["id"]))["posts"]
    assert posts[0]["post_date"] == moved.isoformat()
    assert posts[-1]["post_date"] == (moved + timedelta(days=14)).isoformat()


async def test_cannot_edit_while_generating_and_delete_cancels(world: World) -> None:
    user = await world.user()
    campaign = await world.campaign(user)
    path = f"/campaigns/{campaign['id']}"
    job_id = await world.start(f"{path}/generate", user)
    await world.call("PATCH", path, user, status=409, json={"name": "nope"})

    await world.call("DELETE", path, user, status=204)

    assert (await world.job(user, job_id))["status"] == "cancelled"
    assert await world.balance(user) == 150
    await world.run_jobs()


async def test_deleting_a_brand_cancels_its_jobs(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    campaign = await world.campaign(user, kit)
    job_id = await world.start(f"/campaigns/{campaign['id']}/generate", user)
    await world.call("DELETE", f"/brands/{kit['brand']['id']}", user, status=204)
    assert (await world.job(user, job_id))["status"] == "cancelled"
    assert await world.balance(user) == 150


async def test_calendar_and_strategy_before_generation(world: World) -> None:
    user = await world.user()
    campaign = await world.campaign(user)
    view = await world.calendar(user, campaign["id"])
    assert view["posts"] == [] and view["strategy"] is None
    await world.call("GET", f"/campaigns/{campaign['id']}/strategy", user, status=404)
    await world.call("POST", f"/campaigns/{campaign['id']}/strategy/regenerate", user, status=404)


async def test_templates(world: World) -> None:
    user = await world.user()
    result = await world.generated(user)
    path = f"/campaigns/{result['campaign']['id']}/save-as-template"
    await world.call("POST", path, user, status=422, json={"name": ""})
    template = (await world.call("POST", path, user, status=201, json={"name": "Mine"})).json()
    assert template["config"]["platforms"] == ["instagram", "email"]
    assert template["config"]["pillars"]

    items = (await world.call("GET", "/templates?limit=100", user, status=200)).json()["items"]
    assert len(items) == 5 and items[0]["name"] == "Mine"
    festive = (await world.call("GET", "/templates?objective=festive", user)).json()["items"]
    assert [t["name"] for t in festive] == ["Festive sale"]
