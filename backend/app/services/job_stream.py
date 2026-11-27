"""Server-sent events for one job: current state first, then live Redis events."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from app.core.container import Resources
from app.models import GenerationJob
from app.models.enums import JobStatus
from app.services import jobs
from app.workers import progress as bus

POLL_SEC = 1.0


def format_event(event: str, data: dict[str, Any], event_id: int | None = None) -> str:
    prefix = f"id: {event_id}\n" if event_id is not None else ""
    return f"{prefix}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def terminal_event(job: GenerationJob) -> tuple[str, dict[str, Any]] | None:
    if job.status == JobStatus.succeeded:
        return "done", {"result": job.result or {}}
    if job.status in (JobStatus.failed, JobStatus.cancelled):
        return "error", job.error or {"code": "GENERATION_FAILED", "message": "The job failed"}
    return None


async def _load(resources: Resources, user_id: uuid.UUID, job_id: uuid.UUID) -> GenerationJob:
    async with resources.sessions() as db:
        return await jobs.get_job(db, user_id, job_id)


async def stream_job(
    resources: Resources, user_id: uuid.UUID, job_id: uuid.UUID, last_event_id: int | None
) -> AsyncIterator[str]:
    settings = resources.settings
    pubsub = resources.redis.pubsub()
    # Subscribe before reading state, so nothing can slip between the two.
    await pubsub.subscribe(bus.channel(job_id))
    try:
        sent = last_event_id or 0
        replay = await bus.events_after(resources.redis, job_id, sent)
        if last_event_id is not None:
            for event in replay:
                yield format_event(event.event, event.data, event.id)
                sent = event.id
                if event.event in bus.TERMINAL_EVENTS:
                    return
        job = await _load(resources, user_id, job_id)
        sequence = await bus.current_sequence(resources.redis, job_id)
        if final := terminal_event(job):
            yield format_event(*final, event_id=max(sequence, sent))
            return
        if last_event_id is None:
            latest = next((e for e in reversed(replay) if e.event == "progress"), None)
            snapshot = (
                latest.data
                if latest
                else {"step": job.current_step or "queued", "done": 0, "total": 0,
                      "pct": job.progress}
            )  # fmt: skip
            sent = replay[-1].id if replay else sequence
            yield format_event("progress", snapshot, sent)

        loop = asyncio.get_running_loop()
        deadline = loop.time() + settings.sse_max_duration_sec
        next_beat = loop.time() + settings.sse_heartbeat_sec
        while loop.time() < deadline:
            wait = max(0.01, min(POLL_SEC, next_beat - loop.time()))
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=wait)
            if message and message.get("type") == "message":
                event = bus.JobEvent.from_json(message["data"])
                if event.id > sent:
                    sent = event.id
                    yield format_event(event.event, event.data, event.id)
                    if event.event in bus.TERMINAL_EVENTS:
                        return
            if loop.time() >= next_beat:
                next_beat = loop.time() + settings.sse_heartbeat_sec
                yield ": heartbeat\n\n"
                # Safety net for a lost publish: the database is authoritative.
                if final := terminal_event(await _load(resources, user_id, job_id)):
                    yield format_event(*final)
                    return
    finally:
        await pubsub.unsubscribe(bus.channel(job_id))
        await pubsub.aclose()


async def download_url(resources: Resources, user_id: uuid.UUID, job: GenerationJob) -> str | None:
    """A fresh presigned link for a finished export."""
    from app.services import assets

    if job.status != JobStatus.succeeded or not job.result or "asset_id" not in job.result:
        return None
    async with resources.sessions() as db:
        asset = await assets.get_asset(db, user_id, uuid.UUID(job.result["asset_id"]))
    return assets.download_url(resources, asset, job.result.get("filename"))
