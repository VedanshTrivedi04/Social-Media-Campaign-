"""FastAPI dependencies: resources, DB session, authentication, rate limits and credits."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import CreditsExhausted, EmailNotVerified, Unauthorized
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token
from app.models.user import User
from app.repositories import users as users_repo

bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def get_resources(request: Request) -> Resources:
    resources: Resources = request.app.state.resources
    return resources


Res = Annotated[Resources, Depends(get_resources)]


async def get_db(resources: Res) -> AsyncIterator[AsyncSession]:
    async with resources.sessions() as session:
        yield session


DB = Annotated[AsyncSession, Depends(get_db)]


def client_ip(request: Request) -> str:
    # uvicorn --proxy-headers rewrites this from X-Forwarded-For for trusted proxies only.
    return request.client.host if request.client else "unknown"


ClientIP = Annotated[str, Depends(client_ip)]


async def _limiter(resources: Resources) -> RateLimiter:
    return RateLimiter(resources.redis, enabled=resources.settings.rate_limit_enabled)


async def auth_rate_limit(resources: Res, ip: ClientIP) -> None:
    limiter = await _limiter(resources)
    await limiter.hit("auth", ip, resources.settings.rate_limit_auth_per_min)


async def authenticate(
    resources: Resources, db: AsyncSession, credentials: HTTPAuthorizationCredentials | None
) -> User:
    if credentials is None:
        raise Unauthorized()
    user_id = decode_access_token(credentials.credentials, resources.settings)
    limiter = await _limiter(resources)
    await limiter.hit("general", str(user_id), resources.settings.rate_limit_general_per_min)
    user = await users_repo.get_active(db, user_id)
    if user is None:
        raise Unauthorized("Account is not available")
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return user


async def get_current_user(
    resources: Res,
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    return await authenticate(resources, db, credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_stream_user_id(
    resources: Res,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> uuid.UUID:
    """Authenticate without holding a DB connection for the life of a streaming response."""
    async with resources.sessions() as db:
        user = await authenticate(resources, db, credentials)
        return user.id


async def require_verified(user: CurrentUser) -> User:
    if not user.is_verified:
        raise EmailNotVerified()
    return user


VerifiedUser = Annotated[User, Depends(require_verified)]


async def generate_rate_limit(resources: Res, user: CurrentUser) -> None:
    limiter = await _limiter(resources)
    await limiter.hit("generate", str(user.id), resources.settings.rate_limit_generate_per_min)


def require_credits(job_type: str) -> Callable[..., Awaitable[None]]:
    """Cheap early rejection. Only for routes with no path resource: the authoritative,
    row-locked check happens in the service after ownership, so strangers still get 404."""

    async def dependency(resources: Res, user: VerifiedUser) -> None:
        needed = resources.settings.credit_cost(job_type)
        if user.credits_balance < needed:
            raise CreditsExhausted(details={"required": needed, "balance": user.credits_balance})

    return dependency
