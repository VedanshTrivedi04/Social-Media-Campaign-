from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Template
from app.models.enums import Objective
from app.repositories.pagination import Page, paginate


async def list_templates(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    objective: Objective | None = None,
) -> Page[Template]:
    stmt = select(Template).where(or_(Template.user_id == user_id, Template.user_id.is_(None)))
    if objective:
        stmt = stmt.where(Template.objective == objective)
    return await paginate(db, stmt, Template, cursor=cursor, limit=limit)


async def global_template_by_name(db: AsyncSession, name: str) -> Template | None:
    return await db.scalar(
        select(Template).where(Template.user_id.is_(None), Template.name == name)
    )
