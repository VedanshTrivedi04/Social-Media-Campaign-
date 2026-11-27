"""Strategy versions and per-post editing, regeneration, AI edits, variants, versions."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.ai.types import ProviderError
from tests.conftest import Account, World


async def setup(world: World, **overrides: Any) -> tuple[Account, dict[str, Any]]:
    user = await world.user()
    return user, await world.generated(user, **overrides)


def untouched(before: list[dict[str, Any]], after: list[dict[str, Any]], changed: str) -> None:
    old = {p["id"]: p for p in before if p["id"] != changed}
    new = {p["id"]: p for p in after if p["id"] != changed}
    assert old == new


async def test_strategy_versions_edit_restore_and_regenerate(world: World) -> None:
    user, result = await setup(world)
    base = f"/campaigns/{result['campaign']['id']}/strategy"
    original = (await world.call("GET", base, user, status=200)).json()

    edited = dict(original["data"], tagline="My own tagline")
    second = (await world.call("PATCH", base, user, status=200, json={"data": edited})).json()
    assert (second["version"], second["created_by"], second["is_current"]) == (2, "user", True)

    bad = dict(edited, pillars=[dict(edited["pillars"][0], share_pct=10)] * 2)
    await world.call("PATCH", base, user, status=422, json={"data": bad})

    job = await world.run(f"{base}/regenerate", user, {"instructions": "More festive"})
    assert job["status"] == "succeeded" and job["result"]["version"] == 3
    assert job["credits_cost"] == 2

    restored = (await world.call("POST", f"{base}/restore/2", user, status=200)).json()
    assert restored["version"] == 4 and restored["data"]["tagline"] == "My own tagline"
    await world.call("POST", f"{base}/restore/99", user, status=404)

    versions = (await world.call("GET", f"{base}/versions", user, status=200)).json()["items"]
    assert [v["version"] for v in versions] == [4, 3, 2, 1]
    assert [v["is_current"] for v in versions] == [True, False, False, False]
    # The calendar is not rewritten by strategy changes.
    assert (await world.calendar(user, result["campaign"]["id"]))["posts"] == result["posts"]


async def test_strategy_is_locked_while_regenerating(world: World) -> None:
    user, result = await setup(world)
    base = f"/campaigns/{result['campaign']['id']}/strategy"
    data = (await world.call("GET", base, user)).json()["data"]
    await world.start(f"{base}/regenerate", user)
    await world.call("PATCH", base, user, status=409, json={"data": data})
    await world.call("POST", f"{base}/regenerate", user, status=409)


async def test_manual_edit_move_and_status(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][2]
    path = f"/posts/{post['id']}"
    ctas = [{"text": f"CTA {i}", "type": "shop"} for i in range(3)]

    updated = (
        await world.call(
            "PATCH",
            path,
            user,
            status=200,
            json={
                "topic": "New topic",
                "day_number": 9,
                "post_time": "21:15",
                "status": "approved",
                "position": 99,
                "content": {"ctas": ctas, "hashtags": ["#one"]},
            },
        )
    ).json()

    start = date.fromisoformat(result["campaign"]["start_date"])
    assert updated["post_date"] == (start + timedelta(days=8)).isoformat()
    assert (updated["day_number"], updated["post_time"]) == (9, "21:15:00")
    assert updated["status"] == "approved"
    assert updated["content"]["ctas"] == ctas and updated["content"]["version"] == 2
    assert updated["content"]["captions"] == post["content"]["captions"]
    assert updated["content"]["quality_score"] == post["content"]["quality_score"]
    untouched(
        result["posts"], (await world.calendar(user, post["campaign_id"]))["posts"], post["id"]
    )

    await world.call("PATCH", path, user, status=422, json={"day_number": 16})
    await world.call("PATCH", path, user, status=422, json={"content": {"ctas": ctas[:1]}})
    await world.call("PATCH", path, user, status=422, json={"status": "published"})


async def test_user_edits_with_banned_claims_are_flagged_not_blocked(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][0]
    captions = post["content"]["captions"]
    captions[0]["text"] = "Guaranteed results, and never cheap!"
    body = {"content": {"captions": captions}}
    updated = (
        await world.call("PATCH", f"/posts/{post['id']}", user, status=200, json=body)
    ).json()
    issues = " ".join(updated["content"]["score_breakdown"]["issues"])
    assert "guaranteed" in issues and "cheap" in issues


async def test_regenerate_one_post_leaves_others_alone_and_is_restorable(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][4]
    path = f"/posts/{post['id']}"

    job = await world.run(f"{path}/regenerate", user, {"instructions": "Mention mornings"})

    assert job["status"] == "succeeded" and job["credits_cost"] == 1
    after = (await world.call("GET", path, user)).json()
    assert after["content"]["version"] == 2
    assert "Mention mornings" in after["content"]["captions"][1]["text"]
    assert after["content"]["quality_score"] is not None
    assert {v["platform"] for v in after["variants"]} == {v["platform"] for v in post["variants"]}
    untouched(
        result["posts"], (await world.calendar(user, post["campaign_id"]))["posts"], post["id"]
    )

    versions = (await world.call("GET", f"{path}/versions", user, status=200)).json()["items"]
    assert [(v["version"], v["source"]) for v in versions] == [(2, "ai"), (1, "ai")]
    assert versions[1]["data"]["captions"] == post["content"]["captions"]
    assert versions[1]["data"]["quality_score"] == post["content"]["quality_score"]

    restored = (await world.call("POST", f"{path}/restore/1", user, status=200)).json()
    assert restored["content"]["version"] == 3
    assert restored["content"]["captions"] == post["content"]["captions"]
    await world.call("POST", f"{path}/restore/42", user, status=404)


async def test_regenerate_single_field_changes_only_that_field(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][0]
    job = await world.run(f"/posts/{post['id']}/regenerate", user, {"field": "captions"})
    assert job["status"] == "succeeded"
    after = (await world.call("GET", f"/posts/{post['id']}", user)).json()
    assert after["content"]["captions"] != post["content"]["captions"]
    for name in ("ctas", "hashtags", "creative_brief", "script"):
        assert after["content"][name] == post["content"][name]
    assert after["variants"] == post["variants"]


async def test_regenerate_without_body_and_script_rules(world: World) -> None:
    user, result = await setup(world)
    video = next(p for p in result["posts"] if p["format"] == "reel")
    static = next(p for p in result["posts"] if p["format"] not in ("reel", "video"))
    await world.call(
        "POST", f"/posts/{static['id']}/regenerate", user, status=422, json={"field": "script"}
    )
    job = await world.run(f"/posts/{video['id']}/regenerate", user, {"field": "script"})
    assert job["status"] == "succeeded"
    for field in ("brief", "ctas", "hashtags"):
        job = await world.run(f"/posts/{video['id']}/regenerate", user, {"field": field})
        assert job["status"] == "succeeded", field
    assert (await world.run(f"/posts/{static['id']}/regenerate", user))["status"] == "succeeded"
    await world.call(
        "POST", f"/posts/{video['id']}/regenerate", user, status=422, json={"field": "hook"}
    )


async def test_ai_edit_one_caption_only(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][1]
    path = f"/posts/{post['id']}"

    job = await world.run(
        f"{path}/ai-edit", user, {"action": "shorter", "field": "captions", "index": 1}
    )

    assert job["status"] == "succeeded"
    after = (await world.call("GET", path, user)).json()["content"]
    old = post["content"]["captions"]
    assert len(after["captions"][1]["text"]) < len(old[1]["text"])
    assert (after["captions"][0], after["captions"][2]) == (old[0], old[2])
    assert after["ctas"] == post["content"]["ctas"]
    untouched(
        result["posts"], (await world.calendar(user, post["campaign_id"]))["posts"], post["id"]
    )
    versions = (await world.call("GET", f"{path}/versions", user)).json()["items"]
    assert versions[0]["source"] == "ai_edit"


async def test_ai_edit_whole_field_and_translate(world: World) -> None:
    user, result = await setup(world)
    path = f"/posts/{result['posts'][0]['id']}/ai-edit"
    job = await world.run(
        path, user, {"action": "translate", "field": "ctas", "index": 0, "target_language": "hindi"}
    )
    assert job["status"] == "succeeded"
    content = (await world.call("GET", path.removesuffix("/ai-edit"), user)).json()["content"]
    assert content["ctas"][0]["text"].startswith("[hindi]")
    request = next(
        r
        for r in reversed(world.resources.llm.requests)
        if r.step_name == "ai_edit"  # type: ignore[attr-defined]
    )
    assert "Devanagari" in request.system
    job = await world.run(path, user, {"action": "urgent", "field": "captions"})
    assert job["status"] == "succeeded"


async def test_ai_edit_validation(world: World) -> None:
    user, result = await setup(world)
    path = f"/posts/{result['posts'][0]['id']}/ai-edit"
    for body in (
        {"action": "translate", "field": "captions"},
        {"action": "shorter", "field": "hashtags", "index": 1},
        {"action": "shorter", "field": "captions", "index": 3},
        {"action": "rhyme", "field": "captions"},
    ):
        await world.call("POST", path, user, status=422, json=body)


async def test_variants_job(world: World) -> None:
    user, result = await setup(world)
    post = result["posts"][0]
    path = f"/posts/{post['id']}"
    platforms = ["facebook", "linkedin", "x", "youtube", "whatsapp", "google_ads"]

    job = await world.run(f"{path}/variants", user, {"platforms": platforms})

    assert job["status"] == "succeeded"
    variants = {v["platform"]: v for v in (await world.call("GET", path, user)).json()["variants"]}
    assert set(platforms) <= set(variants)
    assert variants["x"]["content"]["tweets"] and variants["google_ads"]["content"]["headlines"]
    assert all(v["is_valid"] and v["char_count"] > 0 for v in variants.values())
    await world.call(
        "POST", f"{path}/variants", user, status=422, json={"platforms": [post["platform"]]}
    )
    await world.call("POST", f"{path}/variants", user, status=422, json={"platforms": []})


async def test_one_job_per_post_at_a_time(world: World) -> None:
    user, result = await setup(world)
    path = f"/posts/{result['posts'][0]['id']}"
    await world.start(f"{path}/regenerate", user)
    response = await world.call("POST", f"{path}/regenerate", user, status=409)
    assert response.json()["error"]["code"] == "CONFLICT"
    await world.start(f"/posts/{result['posts'][1]['id']}/regenerate", user)


async def test_failed_post_job_changes_nothing_and_refunds(world: World) -> None:
    user, result = await setup(world)
    balance = await world.balance(user)
    post = result["posts"][0]
    for provider in ("claude", "openai"):
        world.resources.llm.set_hook(  # type: ignore[attr-defined]
            provider, lambda _: ProviderError("down", retryable=False)
        )
    job = await world.run(f"/posts/{post['id']}/regenerate", user)
    assert job["status"] == "failed"
    assert await world.balance(user) == balance
    assert (await world.call("GET", f"/posts/{post['id']}", user)).json() == post


async def test_image_feature_flag(world: World) -> None:
    user, result = await setup(world)
    path = f"/posts/{result['posts'][0]['id']}/image"
    off = await world.call("POST", path, user, status=409)
    assert off.json()["error"]["details"] == {"feature": "image_generation"}

    world.resources.settings.feature_image_generation = True
    job = await world.run(path, user)
    assert job["status"] == "succeeded" and job["credits_cost"] == 3
    assets = (await world.call("GET", "/assets?kind=creative", user)).json()["items"]
    assert assets[0]["id"] == job["result"]["asset_id"]
    assert assets[0]["source"] == "ai" and assets[0]["prompt"]


async def test_posts_without_content(world: World) -> None:
    user = await world.user()
    campaign = await world.campaign(user)
    for provider in ("claude", "openai"):
        world.resources.llm.set_hook(  # type: ignore[attr-defined]
            provider,
            lambda r: ProviderError("down", retryable=False) if r.step_name == "post" else None,
        )
    await world.run(f"/campaigns/{campaign['id']}/generate", user)
    post = (await world.calendar(user, campaign["id"]))["posts"][0]
    path = f"/posts/{post['id']}"
    await world.call("PATCH", path, user, status=409, json={"content": {"hashtags": ["#a"]}})
    await world.call(
        "POST", f"{path}/ai-edit", user, status=409, json={"action": "shorter", "field": "ctas"}
    )
    await world.call("POST", f"{path}/variants", user, status=409, json={"platforms": ["x"]})
    await world.call("POST", f"{path}/regenerate", user, status=409, json={"field": "ctas"})
    for provider in ("claude", "openai"):
        world.resources.llm.set_hook(provider, None)  # type: ignore[attr-defined]
    job = await world.run(f"{path}/regenerate", user)
    assert job["status"] == "succeeded"
