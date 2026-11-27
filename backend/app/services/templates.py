from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Template
from app.models.enums import Objective
from app.repositories import campaigns as campaigns_repo
from app.repositories import templates as templates_repo
from app.repositories.pagination import Page
from app.services.campaigns import get_campaign


async def list_templates(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    cursor: str | None,
    limit: int,
    objective: Objective | None,
) -> Page[Template]:
    return await templates_repo.list_templates(
        db, user_id, cursor=cursor, limit=limit, objective=objective
    )


async def save_from_campaign(
    db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID, name: str
) -> Template:
    """Keep the reusable settings; nothing brand-specific is copied."""
    campaign = await get_campaign(db, user_id, campaign_id)
    strategy = await campaigns_repo.current_strategy(db, user_id, campaign_id)
    config: dict[str, object] = {
        "duration_days": campaign.duration_days,
        "budget_inr": campaign.budget_inr,
        "platforms": list(campaign.platforms),
        "languages": list(campaign.languages),
        "extra_instructions": campaign.extra_instructions,
    }
    if strategy:
        config["pillars"] = strategy.data.get("pillars", [])
        config["posting_frequency"] = strategy.data.get("posting_frequency")
    template = Template(user_id=user_id, name=name, objective=campaign.objective, config=config)
    db.add(template)
    await db.commit()
    return template
