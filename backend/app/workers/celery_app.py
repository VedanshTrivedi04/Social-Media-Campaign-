"""Celery application, queues, time limits and the beat schedule."""

from __future__ import annotations

from typing import Any

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging, worker_process_init
from kombu import Queue

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.sentry import init_sentry

QUEUES = ("generation", "interactive", "media", "default")


def create_celery() -> Celery:
    settings = get_settings()
    app = Celery("campaign_planner", include=["app.workers.tasks"])
    app.conf.update(
        broker_url=settings.redis_url,
        result_backend=settings.redis_url,
        task_queues=[Queue(name) for name in QUEUES],
        task_default_queue="default",
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        result_expires=3600,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=240,
        task_time_limit=300,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"visibility_timeout": 3600},
        timezone="Asia/Kolkata",
        beat_schedule={
            "reset-monthly-credits": {
                "task": "maintenance.reset_credits",
                "schedule": crontab(minute=5),
            },
            "reap-stuck-jobs": {
                "task": "maintenance.reap_jobs",
                "schedule": crontab(minute="*/5"),
            },
            "cleanup-expired": {
                "task": "maintenance.cleanup",
                "schedule": crontab(hour=3, minute=30),
            },
            "purge-deleted-accounts": {
                "task": "maintenance.purge_accounts",
                "schedule": crontab(hour=4, minute=0),
            },
        },
    )
    return app


celery_app = create_celery()


@setup_logging.connect
def _logging(**_: Any) -> None:
    configure_logging(get_settings().log_level)


@worker_process_init.connect
def _sentry(**_: Any) -> None:
    init_sentry(get_settings())
