"""Job progress over Redis pub/sub, with a short replay log for `Last-Event-ID`, and
the cooperative cancel flag."""

from __future__ import annotations

import json
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any, cast

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

log = structlog.get_logger(__name__)
TTL_SEC = 3600
HISTORY_LIMIT = 200
TERMINAL_EVENTS = ("done", "error")


def channel(job_id: uuid.UUID) -> str:
    return f"job:{job_id}"


def _history_key(job_id: uuid.UUID) -> str:
    return f"job:{job_id}:events"


def _sequence_key(job_id: uuid.UUID) -> str:
    return f"job:{job_id}:seq"


def _cancel_key(job_id: uuid.UUID) -> str:
    return f"job:{job_id}:cancel"


@dataclass(frozen=True)
class JobEvent:
    id: int
    event: str
    data: dict[str, Any]

    def to_json(self) -> str:
        return json.dumps({"id": self.id, "event": self.event, "data": self.data})

    @classmethod
    def from_json(cls, raw: str) -> JobEvent:
        parsed = json.loads(raw)
        return cls(int(parsed["id"]), str(parsed["event"]), dict(parsed["data"]))


async def publish(redis: Redis, job_id: uuid.UUID, event: str, data: dict[str, Any]) -> None:
    """Best effort: the database row stays authoritative if Redis is unavailable."""
    try:
        sequence = int(await redis.incr(_sequence_key(job_id)))
        message = JobEvent(sequence, event, data).to_json()
        async with redis.pipeline(transaction=True) as pipe:
            pipe.rpush(_history_key(job_id), message)
            pipe.ltrim(_history_key(job_id), -HISTORY_LIMIT, -1)
            pipe.expire(_history_key(job_id), TTL_SEC)
            pipe.expire(_sequence_key(job_id), TTL_SEC)
            pipe.publish(channel(job_id), message)
            await pipe.execute()
    except RedisError:
        log.error("progress_publish_failed", event_type=event)


async def current_sequence(redis: Redis, job_id: uuid.UUID) -> int:
    return int(await redis.get(_sequence_key(job_id)) or 0)


async def events_after(redis: Redis, job_id: uuid.UUID, last_id: int) -> list[JobEvent]:
    raw = await cast("Awaitable[list[Any]]", redis.lrange(_history_key(job_id), 0, -1))
    events = (JobEvent.from_json(str(item)) for item in raw)
    return sorted((e for e in events if e.id > last_id), key=lambda e: e.id)


async def request_cancel(redis: Redis, job_id: uuid.UUID) -> None:
    await redis.set(_cancel_key(job_id), "1", ex=TTL_SEC)


async def cancel_requested(redis: Redis, job_id: uuid.UUID) -> bool:
    return bool(await redis.exists(_cancel_key(job_id)))
