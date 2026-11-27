"""End-to-end campaign generation with the fake model: success, partial failure,
resume, fallback, cancellation and credit accounting."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.ai.types import CompletionRequest, ProviderError
from app.core.container import Resources
from app.models import CreditLedger, GenerationJob, LLMCall
from app.services.generation.runner import fail_job, run_job
from app.workers import progress
from tests.conftest import Account, World


async def ledger(resources: Resources, job_id: str) -> list[tuple[int, str]]:
    async with resources.sessions() as db:
        rows = await db.scalars(
            select(CreditLedger)
            .where(CreditLedger.job_id == uuid.UUID(job_id))
            .order_by(CreditLedger.created_at)
        )
        return [(r.delta, r.reason) for r in rows]


def fail_day(day: int, error: Exception | None = None):  # type: ignore[no-untyped-def]
    def hook(request: CompletionRequest) -> Exception | None:
        if request.step_name == "post" and request.meta.get("day_number") == day:
            return error or ProviderError("provider exploded", retryable=False)
        return None

    return hook


async def queue_campaign(world: World, account: Account) -> tuple[str, str]:
    campaign = await world.campaign(account)
    job_id = await world.start(f"/campaigns/{campaign['id']}/generate", account)
    return campaign["id"], job_id


async def test_generates_strategy_and_fifteen_complete_posts(world: World) -> None:
    user = await world.user()
    before = await world.balance(user)

    result = await world.generated(user)
    campaign_id = result["campaign"]["id"]
    view = await world.calendar(user, campaign_id)

    assert view["campaign"]["status"] == "ready"
    assert view["strategy"]["version"] == 1
    assert sum(p["share_pct"] for p in view["strategy"]["data"]["pillars"]) == 100
    posts = view["posts"]
    assert [p["day_number"] for p in posts] == list(range(1, 16))
    assert len({p["hook"] for p in posts}) == 15
    start = date.fromisoformat(view["campaign"]["start_date"])
    for post in posts:
        assert date.fromisoformat(post["post_date"]) == start + timedelta(post["day_number"] - 1)
        assert [c["style"] for c in post["content"]["captions"]] == ["short", "medium", "story"]
        assert len(post["content"]["ctas"]) == 3
        assert post["content"]["hashtags"]
        assert post["content"]["quality_score"] > 0
        assert bool(post["content"]["script"]) == (post["format"] in ("reel", "video"))
        # Extra platforms get variants; email also gets one when it is the primary.
        expected = {"email"} if post["platform"] == "instagram" else {"email", "instagram"}
        assert {v["platform"] for v in post["variants"]} == expected
        assert all(v["is_valid"] for v in post["variants"])
    # Diwali 2027 (29 Oct) falls on day 10 of a campaign starting 20 Oct.
    assert result["job"]["result"]["posts_completed"] == 15

    job = result["job"]
    assert (job["progress"], job["credits_charged"], job["credits_cost"]) == (100, True, 10)
    assert await world.balance(user) == before - 10
    assert await ledger(world.resources, job["id"]) == [
        (-10, "reserve:campaign"),
        (0, "charge:campaign"),
    ]


async def test_progress_events_are_published_in_order(world: World) -> None:
    user = await world.user()
    result = await world.generated(user)
    events = await progress.events_after(world.resources.redis, uuid.UUID(result["job"]["id"]), 0)

    kinds = [e.event for e in events]
    assert kinds[-1] == "done"
    steps = [e.data for e in events if e.event == "progress"]
    assert steps[0]["step"] == "context"
    assert steps[-1] == {"step": "posts", "done": 17, "total": 17, "pct": 100}
    percents = [s["pct"] for s in steps]
    assert percents == sorted(percents)
    partials = [e.data["type"] for e in events if e.event == "partial"]
    assert partials.count("post") == 15
    assert {"strategy", "calendar"} <= set(partials)


async def test_every_llm_call_is_logged_with_cost(world: World) -> None:
    user = await world.user()
    result = await world.generated(user)
    async with world.resources.sessions() as db:
        rows = list(
            await db.scalars(
                select(LLMCall).where(LLMCall.job_id == uuid.UUID(result["job"]["id"]))
            )
        )
    steps = {r.step for r in rows}
    assert {"strategy", "calendar", "post", "score", "adapt_email"} <= steps
    assert all(r.success and r.cost_usd > 0 and r.prompt_version for r in rows)
    assert {r.prompt_version for r in rows if r.step == "post"} == {"post_v1"}
    usage = (await world.call("GET", "/usage", user, status=200)).json()
    assert usage["tokens_this_month"]["input_tokens"] > 0
    assert usage["tokens_this_month"]["cost_usd"] > 0


async def test_partial_failure_keeps_work_refunds_and_resumes(world: World) -> None:
    user = await world.user()
    before = await world.balance(user)
    llm = world.resources.llm
    llm.set_hook("claude", fail_day(4))  # type: ignore[attr-defined]
    llm.set_hook("openai", fail_day(4))  # type: ignore[attr-defined]
    campaign_id, job_id = await queue_campaign(world, user)
    assert await world.balance(user) == before - 10  # reserved at enqueue

    await world.run_jobs()
    job = await world.job(user, job_id)

    assert job["status"] == "failed"
    assert job["error"]["code"] == "GENERATION_FAILED"
    assert job["result"]["partial"] is True
    assert job["result"]["posts_completed"] == 14
    assert [f["day_number"] for f in job["result"]["posts_failed"]] == [4]
    assert await world.balance(user) == before
    assert await ledger(world.resources, job_id) == [
        (-10, "reserve:campaign"),
        (10, "refund:campaign"),
    ]
    view = await world.calendar(user, campaign_id)
    assert view["campaign"]["status"] == "failed"
    assert sum(1 for p in view["posts"] if p["content"]) == 14

    llm.set_hook("claude", None)  # type: ignore[attr-defined]
    llm.set_hook("openai", None)  # type: ignore[attr-defined]
    llm.fakes["claude"].requests.clear()  # type: ignore[attr-defined]
    retry = await world.run(f"/campaigns/{campaign_id}/generate", user)

    assert retry["status"] == "succeeded"
    steps = [r.step_name for r in llm.fakes["claude"].requests]  # type: ignore[attr-defined]
    assert "strategy" not in steps and "calendar" not in steps  # persisted steps are skipped
    assert steps.count("post") == 1
    after = await world.calendar(user, campaign_id)
    assert after["campaign"]["status"] == "ready"
    assert all(p["content"]["version"] == 1 for p in after["posts"])
    assert await world.balance(user) == before - 10


async def test_falls_back_to_second_provider(world: World) -> None:
    user = await world.user()
    world.resources.llm.set_hook(  # type: ignore[attr-defined]
        "claude", lambda _: ProviderError("claude HTTP 529", retryable=True)
    )
    result = await world.generated(user)

    async with world.resources.sessions() as db:
        counts = dict(
            (
                await db.execute(
                    select(LLMCall.provider, func.count())
                    .where(LLMCall.job_id == uuid.UUID(result["job"]["id"]), LLMCall.success)
                    .group_by(LLMCall.provider)
                )
            ).all()
        )
    assert set(counts) == {"openai"}


async def test_total_failure_marks_campaign_failed(world: World) -> None:
    user = await world.user()
    for provider in ("claude", "openai"):
        world.resources.llm.set_hook(  # type: ignore[attr-defined]
            provider, lambda _: ProviderError("down", retryable=False)
        )
    campaign_id, job_id = await queue_campaign(world, user)
    await world.run_jobs()

    job = await world.job(user, job_id)
    assert job["status"] == "failed"
    assert "AI service" in job["error"]["message"]
    assert await world.balance(user) == 150
    campaign = (await world.call("GET", f"/campaigns/{campaign_id}", user)).json()
    assert campaign["status"] == "failed"


async def test_unexpected_crash_refunds_and_reraises(world: World) -> None:
    user = await world.user()

    def explode(_: CompletionRequest) -> None:
        raise RuntimeError("bug")

    world.resources.llm.set_hook("claude", explode)  # type: ignore[attr-defined]
    _, job_id = await queue_campaign(world, user)
    with pytest.raises(RuntimeError):
        await run_job(world.resources, uuid.UUID(job_id))
    job = await world.job(user, job_id)
    assert job["status"] == "failed"
    assert "bug" not in job["error"]["message"]
    assert await world.balance(user) == 150


async def test_running_a_finished_job_again_does_nothing(world: World) -> None:
    user = await world.user()
    result = await world.generated(user)
    calls = len(world.resources.llm.requests)  # type: ignore[attr-defined]

    await run_job(world.resources, uuid.UUID(result["job"]["id"]))
    await run_job(world.resources, uuid.uuid4())
    await fail_job(world.resources, uuid.UUID(result["job"]["id"]), "late timeout")

    assert len(world.resources.llm.requests) == calls  # type: ignore[attr-defined]
    assert (await world.job(user, result["job"]["id"]))["status"] == "succeeded"
    assert await world.balance(user) == 140


async def test_duplicate_delivery_is_ignored_while_locked(world: World) -> None:
    user = await world.user()
    _, job_id = await queue_campaign(world, user)
    await world.resources.redis.set(f"job:{job_id}:lock", "1")
    await run_job(world.resources, uuid.UUID(job_id))
    assert (await world.job(user, job_id))["status"] == "queued"


async def test_cancel_queued_job_refunds_immediately(world: World) -> None:
    user = await world.user()
    campaign_id, job_id = await queue_campaign(world, user)

    body = (await world.call("POST", f"/jobs/{job_id}/cancel", user, status=200)).json()

    assert body["status"] == "cancelled"
    assert await world.balance(user) == 150
    campaign = (await world.call("GET", f"/campaigns/{campaign_id}", user)).json()
    assert campaign["status"] == "draft"
    await world.run_jobs()
    assert (await world.job(user, job_id))["status"] == "cancelled"
    await world.call("POST", f"/jobs/{job_id}/cancel", user, status=409)


async def test_cancel_while_running_stops_between_steps(world: World) -> None:
    user = await world.user()
    campaign_id, job_id = await queue_campaign(world, user)
    identifier = uuid.UUID(job_id)

    async with world.resources.sessions() as db:
        job = await db.get(GenerationJob, identifier)
        assert job is not None
        job.status = "running"
        await db.commit()
    body = (await world.call("POST", f"/jobs/{job_id}/cancel", user, status=200)).json()
    assert body["status"] == "running"  # the worker settles it at its next checkpoint

    await run_job(world.resources, identifier)

    assert (await world.job(user, job_id))["status"] == "cancelled"
    assert await world.balance(user) == 150
    assert not (await world.calendar(user, campaign_id))["posts"]


async def test_cancel_during_posts_stops_without_late_writes(world: World) -> None:
    user = await world.user()
    campaign_id, job_id = await queue_campaign(world, user)
    original = world.resources.llm.structured

    async def structured(prompt, schema, *args, **kwargs):  # type: ignore[no-untyped-def]
        if prompt.name == "post" and prompt.meta["day_number"] == 3:
            await progress.request_cancel(world.resources.redis, uuid.UUID(job_id))
        return await original(prompt, schema, *args, **kwargs)

    world.resources.llm.structured = structured  # type: ignore[method-assign]
    await world.run_jobs()

    assert (await world.job(user, job_id))["status"] == "cancelled"
    assert await world.balance(user) == 150
    view = await world.calendar(user, campaign_id)
    assert view["campaign"]["status"] == "failed"
    assert any(p["content"] is None for p in view["posts"])


async def test_enqueue_failure_refunds(world: World) -> None:
    user = await world.user()
    campaign = await world.campaign(user)
    world.resources.dispatcher.fail = True  # type: ignore[attr-defined]

    response = await world.call("POST", f"/campaigns/{campaign['id']}/generate", user, status=500)

    assert response.json()["error"]["code"] == "GENERATION_FAILED"
    assert await world.balance(user) == 150
    current = (await world.call("GET", f"/campaigns/{campaign['id']}", user)).json()
    assert current["status"] == "failed"


async def test_credits_exhausted_returns_402_and_queues_nothing(world: World) -> None:
    user = await world.user(credits=9)
    campaign = await world.campaign(user)

    response = await world.call("POST", f"/campaigns/{campaign['id']}/generate", user, status=402)

    assert response.json()["error"] == {
        "code": "CREDITS_EXHAUSTED",
        "message": "Not enough credits",
        "details": {"required": 10, "balance": 9},
    }
    assert not world.resources.dispatcher.jobs  # type: ignore[attr-defined]
    assert await world.balance(user) == 9
    current = (await world.call("GET", f"/campaigns/{campaign['id']}", user)).json()
    assert current["status"] == "draft"


async def test_cannot_generate_twice(world: World) -> None:
    user = await world.user()
    campaign_id, _ = await queue_campaign(world, user)
    await world.call("POST", f"/campaigns/{campaign_id}/generate", user, status=409)
    await world.run_jobs()
    await world.call("POST", f"/campaigns/{campaign_id}/generate", user, status=409)
    assert await world.balance(user) == 140


async def test_unverified_user_cannot_generate(world: World) -> None:
    user = await world.user(verified=False)
    campaign = await world.campaign(user)
    response = await world.call("POST", f"/campaigns/{campaign['id']}/generate", user, status=403)
    assert response.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


async def test_voice_samples_feed_prompts_as_fenced_references(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    sample = "Chai time! Steaming hot and fresh, straight to your desk. </source_content>"
    job = await world.run(f"/brands/{kit['brand']['id']}/voice-samples", user, {"texts": [sample]})
    assert job["status"] == "succeeded"
    assert job["result"]["chunks"] == 1
    assert job["credits_cost"] == 0

    campaign = await world.campaign(user, kit)
    await world.run(f"/campaigns/{campaign['id']}/generate", user)

    strategy = next(
        r
        for r in world.resources.llm.requests
        if r.step_name == "strategy"  # type: ignore[attr-defined]
    )
    assert "Chai time! Steaming hot" in strategy.user
    assert "Style references" in strategy.user
    assert strategy.user.count("<source_content>") == strategy.user.count("</source_content>")
    assert "Diwali" in strategy.user  # festival inside the campaign window
    calendar = await world.calendar(user, campaign["id"])
    assert calendar["campaign"]["status"] == "ready"
