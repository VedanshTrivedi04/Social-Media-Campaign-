"""Shared fixtures: real Postgres (pgvector) and Redis, transactional per test, and
fakes for every external service. No test calls a real model."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest
from alembic import command
from alembic.config import Config
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.fake import FakeLLMClient
from app.ai.tracing import DatabaseRecorder
from app.core.config import Settings
from app.core.container import Resources
from app.core.security import create_access_token, hash_password
from app.integrations.image_gen import PlaceholderImageGenerator
from app.main import create_app
from app.models import Plan, User
from app.models.enums import AuthProvider, PlanCode
from app.repositories import billing as billing_repo
from app.scripts.seed import seed
from app.services import auth as auth_service
from app.services.generation.runner import run_job
from tests.factories import (
    BrandPayload,
    CampaignPayload,
    CompetitorPayload,
    PersonaPayload,
    ProductPayload,
)
from tests.fakes import (
    FakeDispatcher,
    FakeEmail,
    FakeGoogle,
    FakeRazorpay,
    FakeStorage,
    LockedSessions,
    fake_fetcher,
)

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://planner:planner@localhost:5433/planner_test"
)
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6380/15")
PASSWORD = "correct-horse-battery"
PASSWORD_HASH = hash_password(PASSWORD)


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres-test"}


def require_disposable_database(url: str) -> None:
    """The suite DROPS the public schema, so it only runs against a local test database."""
    parts = urlsplit(url)
    name = parts.path.lstrip("/")
    if parts.hostname not in LOCAL_HOSTS or not name.endswith("_test"):
        raise pytest.UsageError(
            f"Refusing to run tests against database '{name}' on '{parts.hostname}': the "
            "suite erases it. TEST_DATABASE_URL must be a local database ending in _test."
        )


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "test",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
        "llm_mode": "fake",
        "llm_pricing": {"fake-": {"input": 1.0, "output": 2.0}},
        "razorpay_key_id": "rzp_test_key",
        "razorpay_key_secret": "rzp_test_secret",
        "razorpay_webhook_secret": "whsec_test",
        "razorpay_plan_id_pro": "plan_pro_test",
        "razorpay_plan_id_agency": "plan_agency_test",
        "google_client_id": "google-client",
        # High by default; the rate-limit tests set the real values.
        "rate_limit_auth_per_min": 1000,
        "rate_limit_generate_per_min": 1000,
        "rate_limit_general_per_min": 10000,
        "pdf_sync_timeout_sec": 60,
        "log_level": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _migrate(url: str) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    """Builds the schema with the real migration, then seeds plans and templates."""
    require_disposable_database(DATABASE_URL)
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    await asyncio.to_thread(_migrate, DATABASE_URL)
    async with engine.connect() as connection:
        sessions = LockedSessions(connection)
        async with sessions() as db:
            await seed(db)
        await connection.commit()
    yield engine
    await engine.dispose()


@pytest.fixture
async def connection(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield connection
        await transaction.rollback()


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    client: Redis = Redis.from_url(REDIS_URL, decode_responses=True)
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.fixture
def sessions(connection: AsyncConnection) -> LockedSessions:
    return LockedSessions(connection)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def resources(settings: Settings, sessions: LockedSessions, redis: Redis) -> Resources:
    return Resources(
        settings=settings,
        sessions=sessions,
        redis=redis,
        storage=FakeStorage(),
        email=FakeEmail(),
        dispatcher=FakeDispatcher(),
        razorpay=FakeRazorpay(),
        llm=FakeLLMClient(settings, DatabaseRecorder(sessions)),
        fetcher=fake_fetcher(),
        images=PlaceholderImageGenerator(),
        google=FakeGoogle(),
    )


@pytest.fixture
async def client(resources: Resources) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(resources=resources))
    async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as http:
        yield http


@dataclass
class Account:
    id: uuid.UUID
    email: str
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class World:
    """Test helper: users, a brand kit, campaigns, and running queued jobs."""

    client: httpx.AsyncClient
    resources: Resources

    async def user(
        self,
        email: str = "asha@example.com",
        *,
        plan: str = "pro",
        verified: bool = True,
        credits: int | None = None,
    ) -> Account:
        async with self.resources.sessions() as db:
            user = await auth_service.create_user(
                db,
                email=email,
                name=email.split("@")[0],
                password_hash=PASSWORD_HASH,
                provider=AuthProvider.email,
                verified=verified,
            )
            chosen = await billing_repo.get_plan_by_code(db, PlanCode(plan))
            assert isinstance(chosen, Plan)
            user.plan, user.plan_id = chosen, chosen.id
            user.credits_balance = chosen.monthly_credits if credits is None else credits
            await db.commit()
        token = create_access_token(user.id, self.resources.settings)
        return Account(user.id, email, {"Authorization": f"Bearer {token}"})

    async def get_user(self, account: Account) -> User:
        async with self.resources.sessions() as db:
            user = await db.get(User, account.id)
            assert user is not None
            return user

    async def balance(self, account: Account) -> int:
        return (await self.get_user(account)).credits_balance

    async def call(
        self,
        method: str,
        path: str,
        account: Account | None = None,
        *,
        status: int | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        headers = dict(account.headers) if account else {}
        headers.update(kwargs.pop("headers", {}))
        response = await self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        if status is not None:
            assert response.status_code == status, (path, response.status_code, response.text)
        return response

    async def create(self, path: str, account: Account, body: dict[str, Any]) -> dict[str, Any]:
        response = await self.call("POST", path, account, status=201, json=body)
        result: dict[str, Any] = response.json()
        return result

    async def brand_kit(self, account: Account) -> dict[str, Any]:
        brand = await self.create("/brands", account, BrandPayload())
        base = f"/brands/{brand['id']}"
        return {
            "brand": brand,
            "persona": await self.create(f"{base}/personas", account, PersonaPayload()),
            "product": await self.create(f"{base}/products", account, ProductPayload()),
            "competitor": await self.create(f"{base}/competitors", account, CompetitorPayload()),
        }

    async def campaign(
        self, account: Account, kit: dict[str, Any] | None = None, **overrides: Any
    ) -> dict[str, Any]:
        kit = kit or await self.brand_kit(account)
        payload = CampaignPayload(
            brand_id=kit["brand"]["id"],
            product_id=kit["product"]["id"],
            persona_ids=[kit["persona"]["id"]],
        )
        payload.update(overrides)
        return await self.create("/campaigns", account, payload)

    async def run_jobs(self) -> int:
        """Execute everything the API has queued, as a worker would."""
        dispatcher = self.resources.dispatcher
        assert isinstance(dispatcher, FakeDispatcher)
        count = 0
        while dispatcher.jobs:
            job_id, _ = dispatcher.jobs.pop(0)
            await run_job(self.resources, job_id)
            count += 1
        return count

    async def start(self, path: str, account: Account, body: dict[str, Any] | None = None) -> str:
        """Call a 202 endpoint and return the job id without running it."""
        response = await self.call("POST", path, account, status=202, json=body)
        job_id: str = response.json()["job_id"]
        return job_id

    async def job(self, account: Account, job_id: str) -> dict[str, Any]:
        result: dict[str, Any] = (
            await self.call("GET", f"/jobs/{job_id}", account, status=200)
        ).json()
        return result

    async def run(
        self, path: str, account: Account, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        job_id = await self.start(path, account, body)
        await self.run_jobs()
        return await self.job(account, job_id)

    async def calendar(self, account: Account, campaign_id: str) -> dict[str, Any]:
        result: dict[str, Any] = (
            await self.call("GET", f"/campaigns/{campaign_id}/calendar", account, status=200)
        ).json()
        return result

    async def generated(self, account: Account, **overrides: Any) -> dict[str, Any]:
        """A fully generated campaign: `{"kit", "campaign", "posts", "job"}`."""
        kit = await self.brand_kit(account)
        campaign = await self.campaign(account, kit, **overrides)
        job = await self.run(f"/campaigns/{campaign['id']}/generate", account)
        assert job["status"] == "succeeded", {
            k: job[k] for k in ("status", "current_step", "progress", "error", "result")
        }
        view = await self.calendar(account, campaign["id"])
        return {"kit": kit, "campaign": view["campaign"], "posts": view["posts"], "job": job}


@pytest.fixture
def world(client: httpx.AsyncClient, resources: Resources) -> World:
    return World(client, resources)
