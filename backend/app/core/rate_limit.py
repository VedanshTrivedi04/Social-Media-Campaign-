"""Fixed-window rate limiter backed by Redis."""

from __future__ import annotations

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import RateLimited

log = structlog.get_logger(__name__)


class RateLimiter:
    def __init__(self, redis: Redis, *, enabled: bool = True) -> None:
        self.redis = redis
        self.enabled = enabled

    async def hit(self, bucket: str, key: str, limit: int, window_sec: int = 60) -> None:
        if not self.enabled:
            return
        name = f"rl:{bucket}:{key}"
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.set(name, 0, ex=window_sec, nx=True)
                pipe.incr(name)
                pipe.ttl(name)
                _, count, ttl = await pipe.execute()
        except RedisError:
            # Fail open: a Redis outage should not take the whole API down.
            log.error("rate_limit_unavailable", bucket=bucket)
            return
        if int(count) > limit:
            retry_after = max(int(ttl), 1)
            raise RateLimited(
                details={"retry_after_sec": retry_after},
                headers={"Retry-After": str(retry_after)},
            )
