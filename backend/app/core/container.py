"""The set of external resources shared by the API and the workers.

Tests build a `Resources` with fakes; nothing needs monkeypatching.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from redis.asyncio import Redis

from app.ai.client import LLMClient
from app.ai.factory import build_llm_client
from app.ai.scraper import SafeFetcher
from app.core.config import Settings
from app.db.session import SessionFactory, create_engine, create_session_factory
from app.integrations.database_storage import DatabaseStorage
from app.integrations.dispatch import CeleryDispatcher, Dispatcher
from app.integrations.email import EmailSender, build_email_sender
from app.integrations.google_oauth import AuthlibGoogleOAuth, GoogleOAuth
from app.integrations.image_gen import ImageGenerator, build_image_generator
from app.integrations.razorpay_client import RazorpayGateway, SdkRazorpayGateway
from app.integrations.storage import S3Storage, Storage


@dataclass
class Resources:
    settings: Settings
    sessions: SessionFactory
    redis: Redis
    storage: Storage
    email: EmailSender
    dispatcher: Dispatcher
    razorpay: RazorpayGateway
    llm: LLMClient
    fetcher: SafeFetcher
    images: ImageGenerator
    google: GoogleOAuth


def build_storage(settings: Settings, sessions: SessionFactory) -> Storage:
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return DatabaseStorage(settings, sessions)


@asynccontextmanager
async def build_resources(settings: Settings, *, pooled: bool = True) -> AsyncIterator[Resources]:
    engine = create_engine(settings, pooled=pooled)
    sessions = create_session_factory(engine)
    redis: Redis = Redis.from_url(settings.redis_url, decode_responses=True)
    llm = build_llm_client(settings, sessions)
    try:
        yield Resources(
            settings=settings,
            sessions=sessions,
            redis=redis,
            storage=build_storage(settings, sessions),
            email=build_email_sender(settings),
            dispatcher=CeleryDispatcher(),
            razorpay=SdkRazorpayGateway(settings),
            llm=llm,
            fetcher=SafeFetcher(),
            images=build_image_generator(settings),
            google=AuthlibGoogleOAuth(settings),
        )
    finally:
        await llm.aclose()
        await redis.aclose()
        await engine.dispose()
