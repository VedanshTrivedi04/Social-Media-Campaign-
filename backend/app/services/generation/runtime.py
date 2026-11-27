"""What a running job can do: report progress, emit partials and honour cancellation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from app.ai.client import LLMClient
from app.core.config import Settings
from app.core.container import Resources
from app.db.session import SessionFactory
from app.models.enums import TERMINAL_JOB_STATUSES, JobType
from app.repositories import jobs as jobs_repo
from app.workers import progress as bus


class JobCancelled(Exception):
    """The job was cancelled or already settled; stop without writing more."""


class JobFailed(Exception):
    """An expected failure whose message is safe to show the user."""

    def __init__(self, message: str, *, result: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class JobContext:
    resources: Resources
    id: uuid.UUID
    user_id: uuid.UUID
    type: JobType
    params: dict[str, Any]
    campaign_id: uuid.UUID | None
    post_id: uuid.UUID | None

    @property
    def sessions(self) -> SessionFactory:
        return self.resources.sessions

    @property
    def llm(self) -> LLMClient:
        return self.resources.llm

    @property
    def settings(self) -> Settings:
        return self.resources.settings

    async def checkpoint(self) -> None:
        """Called between steps."""
        if await bus.cancel_requested(self.resources.redis, self.id):
            raise JobCancelled
        async with self.sessions() as db:
            job = await jobs_repo.get_job(db, self.user_id, self.id)
        if job is None or job.status in TERMINAL_JOB_STATUSES:
            raise JobCancelled

    async def progress(self, step: str, done: int, total: int) -> None:
        percent = int(done * 100 / total) if total else 0
        async with self.sessions() as db:
            job = await jobs_repo.get_job(db, self.user_id, self.id, lock=True)
            if job is None or job.status in TERMINAL_JOB_STATUSES:
                await db.commit()
                return
            job.progress = percent
            job.current_step = step
            await db.commit()
        await bus.publish(
            self.resources.redis,
            self.id,
            "progress",
            {"step": step, "done": done, "total": total, "pct": percent},
        )

    async def partial(self, kind: str, item_id: uuid.UUID) -> None:
        await bus.publish(
            self.resources.redis, self.id, "partial", {"type": kind, "id": str(item_id)}
        )
