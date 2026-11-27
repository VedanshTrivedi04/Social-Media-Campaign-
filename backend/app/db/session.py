"""Async engine and session factory."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import Settings

TRANSACTION_POOLER_PORT = 6543

# Anything that yields a fresh session as an async context manager.
SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


def connect_args(url: str) -> dict[str, Any]:
    """A transaction-mode pooler (Supabase port 6543) cannot keep prepared statements."""
    if urlsplit(url).port != TRANSACTION_POOLER_PORT:
        return {}
    return {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4().hex}__",
    }


def create_engine(settings: Settings, *, pooled: bool = True) -> AsyncEngine:
    url = settings.database_url
    if not pooled:
        # Celery tasks run one event loop each, so connections must not outlive the task.
        return create_async_engine(url, poolclass=NullPool, connect_args=connect_args(url))
    return create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        connect_args=connect_args(url),
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
