"""Beat tasks, the Celery wiring, and credit locking across real connections."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.core.container import Resources, build_resources
from app.core.errors import CreditsExhausted
from app.integrations.dispatch import QUEUE_BY_JOB_TYPE, CeleryDispatcher
from app.models import (
    Asset,
    CreditLedger,
    EmailToken,
    GenerationJob,
    RefreshToken,
    Subscription,
    User,
)
from app.models.enums import AuthProvider, JobType
from app.services import auth as auth_service
from app.services import jobs as jobs_service
from app.services import maintenance
from app.workers import tasks
from app.workers.celery_app import QUEUES, celery_app
from tests.conftest import World, make_settings


async def test_monthly_reset_refills_due_accounts_once(world: World) -> None:
    due = await world.user("due@example.com", plan="free", credits=1)
    later = await world.user("later@example.com", plan="free", credits=1)
    paid = await world.user("paid@example.com", plan="pro", credits=1)
    past = datetime.now(UTC) - timedelta(days=70)
    async with world.resources.sessions() as db:
        for account in (due, paid):
            user = await db.get(User, account.id)
            assert user is not None
            user.credits_reset_at = past
        pro = await db.get(User, paid.id)
        assert pro is not None
        db.add(
            Subscription(
                user_id=paid.id,
                plan_id=pro.plan_id,
                razorpay_subscription_id="sub_paid",
                status="active",
                current_period_end=datetime.now(UTC) + timedelta(days=5),
            )
        )
        await db.commit()

    assert await maintenance.reset_monthly_credits(world.resources) == 1
    assert await maintenance.reset_monthly_credits(world.resources) == 0

    assert await world.balance(due) == 20
    assert await world.balance(later) == 1
    assert await world.balance(paid) == 1  # refilled by the payment webhook instead
    assert (await world.get_user(due)).credits_reset_at > datetime.now(UTC)
    async with world.resources.sessions() as db:
        entry = await db.scalar(select(CreditLedger).where(CreditLedger.reason == "monthly_reset"))
    assert entry is not None and (entry.delta, entry.balance_after) == (19, 20)


async def test_reaper_fails_and_refunds_stuck_jobs(world: World) -> None:
    user = await world.user()
    kit = await world.brand_kit(user)
    ids = []
    for _ in range(3):
        campaign = await world.campaign(user, kit)
        ids.append(await world.start(f"/campaigns/{campaign['id']}/generate", user))
    now = datetime.now(UTC)
    async with world.resources.sessions() as db:
        stuck = await db.get(GenerationJob, uuid.UUID(ids[0]))
        fresh = await db.get(GenerationJob, uuid.UUID(ids[1]))
        assert stuck and fresh
        stuck.status, stuck.started_at = "running", now - timedelta(minutes=16)
        fresh.status, fresh.started_at = "running", now - timedelta(minutes=14)
        await db.commit()
    assert await world.balance(user) == 120

    assert await maintenance.reap_stuck_jobs(world.resources) == 1

    assert (await world.job(user, ids[0]))["status"] == "failed"
    assert (await world.job(user, ids[1]))["status"] == "running"
    assert await world.balance(user) == 130
    # A queued job whose message was lost is eventually released too.
    assert await maintenance.reap_stuck_jobs(world.resources, now + timedelta(minutes=61)) == 2
    assert await world.balance(user) == 150


async def test_cleanup_removes_expired_tokens_and_abandoned_uploads(world: World) -> None:
    user = await world.user()
    await world.call("POST", "/auth/forgot-password", json={"email": user.email})
    await world.call(
        "POST",
        "/assets/upload-url",
        user,
        status=201,
        json={"kind": "logo", "mime": "image/png", "size": 9},
    )
    assert await maintenance.cleanup_expired(world.resources) == 0
    later = datetime.now(UTC) + timedelta(days=40)

    async def broken(key: str) -> None:
        raise ConnectionError

    original = world.resources.storage.delete
    world.resources.storage.delete = broken  # type: ignore[method-assign]
    assert await maintenance.cleanup_expired(world.resources, later) == 1  # only the token
    world.resources.storage.delete = original  # type: ignore[method-assign]
    assert await maintenance.cleanup_expired(world.resources, later) == 1  # now the upload
    async with world.resources.sessions() as db:
        for model in (EmailToken, RefreshToken, Asset):
            assert await db.scalar(select(func.count()).select_from(model)) == 0


async def test_concurrent_reservations_cannot_overdraw(engine: AsyncEngine, redis) -> None:  # type: ignore[no-untyped-def]
    """Real, separate connections: SELECT ... FOR UPDATE must serialise spending."""
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = make_settings()
    async with factory() as db:
        user = await auth_service.create_user(
            db,
            email=f"race-{uuid.uuid4().hex}@example.com",
            name="Race",
            password_hash=None,
            provider=AuthProvider.email,
            verified=True,
        )
        user.credits_balance = 25
        await db.commit()
    async with build_resources(settings, pooled=False) as built:
        from tests.fakes import FakeDispatcher

        built.dispatcher = FakeDispatcher()

        async def attempt() -> bool:
            async with factory() as db:
                try:
                    await jobs_service.create_job(built, db, user.id, JobType.campaign)
                except CreditsExhausted:
                    await db.rollback()
                    return False
                return True

        try:
            outcomes = await asyncio.gather(*(attempt() for _ in range(6)))
            async with factory() as db:
                row = await db.get(User, user.id)
                assert row is not None
                assert sorted(outcomes) == [False] * 4 + [True] * 2
                assert row.credits_balance == 5

            job_id = built.dispatcher.jobs[0][0]

            async def refund() -> bool:
                async with factory() as db:
                    return await jobs_service.settle(db, user.id, job_id, "cancelled")  # type: ignore[arg-type]

            settled = await asyncio.gather(*(refund() for _ in range(4)))
            async with factory() as db:
                row = await db.get(User, user.id)
                assert row is not None and row.credits_balance == 15  # refunded exactly once
                assert sorted(settled) == [False] * 3 + [True]
        finally:
            async with factory() as db:
                await db.execute(delete(User).where(User.id == user.id))
                await db.commit()


def test_celery_configuration() -> None:
    conf = celery_app.conf
    assert conf.task_acks_late and conf.worker_prefetch_multiplier == 1
    assert {q.name for q in conf.task_queues} == set(QUEUES)
    assert set(QUEUE_BY_JOB_TYPE) == set(JobType)
    assert set(QUEUE_BY_JOB_TYPE.values()) <= set(QUEUES)
    campaign = tasks.run_campaign_task
    assert (campaign.soft_time_limit, campaign.time_limit) == (600, 660)
    scheduled = {entry["task"] for entry in conf.beat_schedule.values()}
    assert scheduled <= set(celery_app.tasks)
    assert len(scheduled) == 4


async def test_dispatcher_routes_to_queues(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **kw: sent.append((name, kw)))
    dispatcher = CeleryDispatcher()
    job = uuid.uuid4()
    task_id = await dispatcher.enqueue_job(job, JobType.campaign)
    await dispatcher.enqueue_job(job, JobType.ai_edit)
    await dispatcher.enqueue_account_purge(job)
    assert [(n, kw["queue"]) for n, kw in sent] == [
        ("jobs.run_campaign", "generation"),
        ("jobs.run", "interactive"),
        ("account.purge", "default"),
    ]
    assert sent[0][1]["task_id"] == task_id and sent[0][1]["args"] == [str(job)]


class _Resources:
    def __init__(self) -> None:
        self.deleted: list[str] = []
        self.redis = self

    async def delete(self, key: str) -> None:
        self.deleted.append(key)


def test_task_wrappers_run_services_and_handle_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import asynccontextmanager

    fake = _Resources()
    calls: list[tuple[str, object]] = []

    @asynccontextmanager
    async def resources(settings, pooled=True):  # type: ignore[no-untyped-def]
        assert pooled is False
        yield fake

    def recorder(name: str, result: object = 1):  # type: ignore[no-untyped-def]
        async def call(res: Resources, *args: object) -> object:
            calls.append((name, args))
            return result

        return call

    monkeypatch.setattr(tasks, "build_resources", resources)
    monkeypatch.setattr(tasks, "run_job", recorder("run"))
    monkeypatch.setattr(tasks, "fail_job", recorder("fail"))
    for name in ("reset_monthly_credits", "reap_stuck_jobs", "cleanup_expired",
                 "purge_deleted_accounts"):  # fmt: skip
        monkeypatch.setattr(tasks.maintenance, name, recorder(name))
    monkeypatch.setattr(tasks.account, "purge_account", recorder("purge", True))
    job = str(uuid.uuid4())

    tasks.run_job_task(job)
    tasks.run_campaign_task(job)
    for task in (tasks.reset_credits_task, tasks.reap_jobs_task, tasks.cleanup_task,
                 tasks.purge_accounts_task):  # fmt: skip
        assert task() == 1
    assert tasks.purge_account_task.apply(args=[job]).get() is True
    assert [c[0] for c in calls][:2] == ["run", "run"]

    async def too_slow(res: Resources, job_id: uuid.UUID) -> None:
        raise SoftTimeLimitExceeded

    monkeypatch.setattr(tasks, "run_job", too_slow)
    tasks.run_campaign_task(job)
    assert calls[-1][0] == "fail" and fake.deleted == [f"job:{job}:lock"]

    async def broken(res: Resources, user_id: uuid.UUID) -> bool:
        raise ConnectionError("storage down")

    monkeypatch.setattr(tasks.account, "purge_account", broken)
    result = tasks.purge_account_task.apply(args=[job])
    assert result.failed()
