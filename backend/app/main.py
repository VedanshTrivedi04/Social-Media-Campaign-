"""Application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.container import Resources, build_resources
from app.core.errors import install_error_handlers
from app.core.logging import RequestIdMiddleware, SecurityHeadersMiddleware, configure_logging
from app.core.sentry import init_sentry


def create_app(settings: Settings | None = None, resources: Resources | None = None) -> FastAPI:
    """`resources` lets tests inject fakes; otherwise they are built at startup."""
    config = settings or (resources.settings if resources else get_settings())
    configure_logging(config.log_level)
    init_sentry(config)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if resources is not None:
            yield
            return
        async with build_resources(config) as built:
            app.state.resources = built
            yield

    app = FastAPI(
        title="AI Marketing Campaign Planner API",
        version="1.0.0",
        description="Single-user SaaS. Errors always use "
        '`{"error": {"code", "message", "details"}}`.',
        lifespan=lifespan,
    )
    if resources is not None:
        app.state.resources = resources
    install_error_handlers(app)
    # The last middleware added is the outermost.
    app.add_middleware(SecurityHeadersMiddleware, hsts=config.is_public)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Last-Event-ID"],
        expose_headers=["X-Request-ID", "Retry-After", "Content-Disposition"],
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(api_router)
    return app
