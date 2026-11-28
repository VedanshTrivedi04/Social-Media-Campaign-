"""File storage inside PostgreSQL, for deployments without object storage."""

from __future__ import annotations

from app.core.config import Settings
from app.db.session import SessionFactory
from app.integrations import file_links
from app.integrations.storage import ObjectInfo
from app.repositories import files as files_repo


class DatabaseStorage:
    def __init__(self, settings: Settings, sessions: SessionFactory) -> None:
        self.settings = settings
        self.sessions = sessions

    def presign_put(self, key: str, content_type: str, size: int, ttl: int) -> str:
        return file_links.create_url(self.settings, "put", key, ttl, type=content_type, size=size)

    def presign_get(self, key: str, ttl: int, filename: str | None = None) -> str:
        extra: dict[str, str | int] = {"name": filename} if filename else {}
        return file_links.create_url(self.settings, "get", key, ttl, **extra)

    async def head(self, key: str) -> ObjectInfo | None:
        async with self.sessions() as db:
            found = await files_repo.info(db, key)
        return ObjectInfo(*found) if found else None

    async def get(self, key: str) -> bytes:
        async with self.sessions() as db:
            found = await files_repo.load(db, key)
        if found is None:
            raise FileNotFoundError(key)
        return found[0]

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        async with self.sessions() as db:
            await files_repo.upsert(db, key, data, content_type)
            await db.commit()

    async def delete(self, key: str) -> None:
        async with self.sessions() as db:
            await files_repo.remove(db, key)
            await db.commit()
