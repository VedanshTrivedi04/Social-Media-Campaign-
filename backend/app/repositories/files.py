"""Stored file bytes, addressed by storage key.

These are not scoped by user: callers reach a key only through an `assets` row they own,
or through a signed link the API issued for that key.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Asset, StoredFile


async def upsert(db: AsyncSession, key: str, data: bytes, content_type: str) -> None:
    stmt = insert(StoredFile).values(id=uuid.uuid4(), key=key, data=data, content_type=content_type)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={"data": data, "content_type": content_type, "updated_at": func.now()},
        )
    )


async def info(db: AsyncSession, key: str) -> tuple[int, str] | None:
    """`(size, content_type)` without loading the bytes."""
    stmt = select(func.octet_length(StoredFile.data), StoredFile.content_type).where(
        StoredFile.key == key
    )
    row = (await db.execute(stmt)).first()
    return (int(row[0]), str(row[1])) if row else None


async def load(db: AsyncSession, key: str) -> tuple[bytes, str] | None:
    stmt = select(StoredFile.data, StoredFile.content_type).where(StoredFile.key == key)
    row = (await db.execute(stmt)).first()
    return (bytes(row[0]), str(row[1])) if row else None


async def remove(db: AsyncSession, key: str) -> None:
    await db.execute(delete(StoredFile).where(StoredFile.key == key))


async def awaiting_upload(db: AsyncSession, key: str) -> bool:
    """True while an unconfirmed asset is waiting for this key."""
    stmt = select(Asset.id).where(Asset.storage_key == key, Asset.is_confirmed.is_(False))
    return await db.scalar(stmt) is not None
