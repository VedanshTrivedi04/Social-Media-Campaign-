"""Seed plans and global templates. Safe to run repeatedly: `make seed`."""

from __future__ import annotations

import asyncio
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import create_engine, create_session_factory
from app.models import Plan, Template
from app.models.enums import Objective, PlanCode
from app.repositories import billing as billing_repo
from app.repositories import templates as templates_repo

PLANS: tuple[dict[str, Any], ...] = (
    {
        "code": PlanCode.free,
        "name": "Free",
        "price_inr": 0,
        "monthly_credits": 20,
        "max_brands": 1,
        "max_campaigns_per_month": 2,
        "features": {"exports": ["csv", "xlsx", "pdf", "ics"], "image_generation": False},
    },
    {
        "code": PlanCode.pro,
        "name": "Pro",
        "price_inr": 999,
        "monthly_credits": 150,
        "max_brands": 3,
        "max_campaigns_per_month": 12,
        "features": {"exports": ["csv", "xlsx", "pdf", "ics"], "image_generation": True},
    },
    {
        "code": PlanCode.agency,
        "name": "Agency",
        "price_inr": 2999,
        "monthly_credits": 600,
        "max_brands": 15,
        "max_campaigns_per_month": 60,
        "features": {"exports": ["csv", "xlsx", "pdf", "ics"], "image_generation": True},
    },
)

_ALL = ["english"]
TEMPLATES: tuple[tuple[str, Objective, list[str], list[tuple[str, int]], str], ...] = (
    (
        "Product launch",
        Objective.launch,
        ["instagram", "facebook", "email"],
        [("Teaser", 30), ("Reveal", 40), ("Proof", 30)],
        "Build anticipation for five days before revealing the product.",
    ),
    (
        "Festive sale",
        Objective.festive,
        ["instagram", "facebook", "whatsapp"],
        [("Festive greetings", 25), ("Offers", 50), ("Gift ideas", 25)],
        "Tie each offer to the festival without stereotypes.",
    ),
    (
        "Lead generation",
        Objective.leads,
        ["linkedin", "email", "google_ads"],
        [("Problem education", 40), ("Case studies", 35), ("Lead magnet", 25)],
        "Every conversion post should point to one landing page.",
    ),
    (
        "Brand awareness",
        Objective.awareness,
        ["instagram", "youtube", "x"],
        [("Brand story", 35), ("Useful tips", 40), ("Community", 25)],
        "Favour short video and shareable hooks.",
    ),
)


async def seed(db: AsyncSession) -> tuple[int, int]:
    """Create or update plans and global templates. Returns rows newly created."""
    plans_created = templates_created = 0
    for values in PLANS:
        plan = await billing_repo.get_plan_by_code(db, values["code"])
        if plan is None:
            db.add(Plan(**values))
            plans_created += 1
        else:
            for key, value in values.items():
                setattr(plan, key, value)
    for name, objective, platforms, pillars, instructions in TEMPLATES:
        if await templates_repo.global_template_by_name(db, name):
            continue
        config = {
            "duration_days": 15,
            "platforms": platforms,
            "languages": _ALL,
            "pillars": [{"name": p, "share_pct": share} for p, share in pillars],
            "extra_instructions": instructions,
        }
        db.add(Template(user_id=None, name=name, objective=objective, config=config))
        templates_created += 1
    await db.commit()
    return plans_created, templates_created


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings, pooled=False)
    async with create_session_factory(engine)() as db:
        plans, templates = await seed(db)
    await engine.dispose()
    structlog.get_logger(__name__).info("seeded", new_plans=plans, new_templates=templates)


if __name__ == "__main__":
    asyncio.run(main())
