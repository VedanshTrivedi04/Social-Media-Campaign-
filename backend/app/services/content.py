"""Saving post content with version history."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models import PostContentRow, PostContentVersion
from app.models.enums import VersionSource
from app.repositories import campaigns as campaigns_repo
from app.schemas.llm.post import PostContent

CONTENT_FIELDS = ("captions", "ctas", "hashtags", "creative_brief", "script")


def to_model(row: PostContentRow) -> PostContent:
    return PostContent.model_validate({name: getattr(row, name) for name in CONTENT_FIELDS})


def snapshot(row: PostContentRow) -> dict[str, Any]:
    data: dict[str, Any] = {name: getattr(row, name) for name in CONTENT_FIELDS}
    data["quality_score"] = float(row.quality_score) if row.quality_score is not None else None
    data["score_breakdown"] = row.score_breakdown
    return data


async def save_content(
    db: AsyncSession,
    user_id: uuid.UUID,
    post_id: uuid.UUID,
    values: dict[str, Any],
    source: VersionSource,
    *,
    score: float | None = None,
    breakdown: dict[str, Any] | None = None,
) -> PostContentRow:
    """Merge `values` onto the latest content as a new version. Does not commit.

    Only the given fields change, so a job editing one field cannot overwrite an edit the
    user made to another field while the job was running.
    """
    # Locking the post serialises version numbering.
    if await campaigns_repo.get_post(db, user_id, post_id, lock=True) is None:
        raise NotFound("post")
    row = await campaigns_repo.get_content(db, user_id, post_id)
    if row is None:
        missing = [f for f in CONTENT_FIELDS if f != "script" and f not in values]
        if missing:
            raise Conflict("This post has no content yet")
        row = PostContentRow(post_id=post_id, version=1, script=None)
        db.add(row)
    else:
        row.version += 1
    for name, value in values.items():
        setattr(row, name, value)
    row.quality_score = Decimal(str(score)) if score is not None else None
    row.score_breakdown = breakdown
    await db.flush()
    db.add(
        PostContentVersion(post_id=post_id, version=row.version, data=snapshot(row), source=source)
    )
    await db.flush()
    return row
