"""The SSE stream: snapshot, live relay, replay, heartbeat and closing."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from app.models import GenerationJob
from app.services.job_stream import stream_job
from app.workers import progress
from tests.conftest import Account, World


def parse(chunks: list[str]) -> list[dict[str, Any]]:
    events = []
    for chunk in chunks:
        if chunk.startswith(":"):
            events.append({"event": "heartbeat"})
            continue
        fields = dict(line.split(": ", 1) for line in chunk.strip().split("\n"))
        events.append(
            {
                "id": int(fields["id"]) if "id" in fields else None,
                "event": fields["event"],
                "data": json.loads(fields["data"]),
            }
        )
    return events


async def queued(world: World) -> tuple[Account, str]:
    user = await world.user()
    campaign = await world.campaign(user)
    return user, await world.start(f"/campaigns/{campaign['id']}/generate", user)


async def collect(world: World, user: Account, job_id: str, last: int | None = None) -> list[str]:
    return [c async for c in stream_job(world.resources, user.id, uuid.UUID(job_id), last)]


async def test_live_stream_shows_progress_partials_and_closes_on_done(world: World) -> None:
    user, job_id = await queued(world)
    chunks: list[str] = []
    started = asyncio.Event()

    async def consume() -> None:
        async for chunk in stream_job(world.resources, user.id, uuid.UUID(job_id), None):
            chunks.append(chunk)
            started.set()

    consumer = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), 5)
    await world.run_jobs()
    await asyncio.wait_for(consumer, 20)

    events = [e for e in parse(chunks) if e["event"] != "heartbeat"]
    assert events[0]["event"] == "progress" and events[0]["data"]["step"] == "queued"
    assert events[-1]["event"] == "done"
    assert events[-1]["data"]["result"]["posts_completed"] == 15
    kinds = {e["event"] for e in events}
    assert kinds == {"progress", "partial", "done"}
    ids = [e["id"] for e in events[1:]]
    assert ids == sorted(set(ids))  # strictly increasing, no duplicates
    assert events[-2]["data"]["pct"] == 100 or events[-2]["event"] == "partial"


async def test_endpoint_returns_event_stream_for_finished_job(world: World) -> None:
    user, job_id = await queued(world)
    await world.run_jobs()

    response = await world.call("GET", f"/jobs/{job_id}/stream", user, status=200)

    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    (event,) = parse(response.text.split("\n\n")[:-1])
    assert event["event"] == "done"


async def test_resume_with_last_event_id_replays_only_what_was_missed(world: World) -> None:
    user, job_id = await queued(world)
    await world.run_jobs()
    history = await progress.events_after(world.resources.redis, uuid.UUID(job_id), 0)
    resume_from = history[-4].id

    response = await world.call(
        "GET",
        f"/jobs/{job_id}/stream",
        user,
        status=200,
        headers={"Last-Event-ID": str(resume_from)},
    )

    events = parse(response.text.split("\n\n")[:-1])
    assert [e["id"] for e in events] == [e.id for e in history[-3:]]
    assert events[-1]["event"] == "done"


async def test_resume_after_history_expired_still_reports_the_outcome(world: World) -> None:
    user, job_id = await queued(world)
    await world.call("POST", f"/jobs/{job_id}/cancel", user, status=200)
    await world.resources.redis.flushdb()

    events = parse(await collect(world, user, job_id, last=3))

    assert [(e["event"], e["data"]["code"]) for e in events] == [("error", "CANCELLED")]


async def test_heartbeat_and_database_safety_net(world: World) -> None:
    user, job_id = await queued(world)
    world.resources.settings.sse_heartbeat_sec = 0.05
    stream = stream_job(world.resources, user.id, uuid.UUID(job_id), None)
    assert parse([await anext(stream)])[0]["event"] == "progress"
    assert await anext(stream) == ": heartbeat\n\n"

    # The terminal publish is lost; the database still ends the stream.
    async with world.resources.sessions() as db:
        job = await db.get(GenerationJob, uuid.UUID(job_id))
        assert job is not None
        job.status, job.error = "failed", {"code": "GENERATION_FAILED", "message": "x"}
        await db.commit()
    rest = parse([chunk async for chunk in stream])
    assert rest[-1] == {
        "id": None,
        "event": "error",
        "data": {"code": "GENERATION_FAILED", "message": "x"},
    }


async def test_stream_ends_after_maximum_duration(world: World) -> None:
    user, job_id = await queued(world)
    world.resources.settings.sse_max_duration_sec = 0.05
    assert len(await collect(world, user, job_id)) >= 1


async def test_stream_requires_ownership_before_streaming(world: World) -> None:
    _, job_id = await queued(world)
    stranger = await world.user("other@example.com")
    response = await world.call("GET", f"/jobs/{job_id}/stream", stranger, status=404)
    assert response.json()["error"]["code"] == "NOT_FOUND"
