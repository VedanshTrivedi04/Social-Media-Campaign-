from __future__ import annotations

import asyncio
from collections.abc import Awaitable

import structlog
from fastapi import APIRouter, Response
from sqlalchemy import text

from app.api.v1.common import errors
from app.core.deps import Res
from app.schemas.api.billing import HealthResponse

router = APIRouter(prefix="/health", tags=["health"])
log = structlog.get_logger(__name__)
TIMEOUT_SEC = 3.0


@router.get(
    "",
    summary="Liveness",
    description="The process is up. Does not touch any dependency.",
    response_model=HealthResponse,
    responses=errors(),
)
async def liveness() -> HealthResponse:
    return HealthResponse(status="ok")


async def _check(name: str, probe: Awaitable[object]) -> tuple[str, str]:
    try:
        await asyncio.wait_for(probe, TIMEOUT_SEC)
    except Exception as exc:
        log.error("readiness_failed", dependency=name, error_type=type(exc).__name__)
        return name, "error"
    return name, "ok"


@router.get(
    "/ready",
    summary="Readiness",
    description="Checks the database and Redis. Returns 503 when either is unreachable.",
    response_model=HealthResponse,
    responses={**errors(), 503: {"model": HealthResponse, "description": "Not ready"}},
)
async def readiness(resources: Res, response: Response) -> HealthResponse:
    async def database() -> None:
        async with resources.sessions() as db:
            await db.execute(text("SELECT 1"))

    async def redis() -> None:
        await resources.redis.ping()

    checks = dict([await _check("database", database()), await _check("redis", redis())])
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = 503
    return HealthResponse(status="ok" if healthy else "degraded", checks=checks)
