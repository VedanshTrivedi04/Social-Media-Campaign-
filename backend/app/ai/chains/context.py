"""Context step: turn stored rows into the typed `CampaignContext` the prompts use."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from app.ai.festivals import festivals_for_campaign
from app.models import Brand, Campaign, Persona, Product
from app.models.enums import Language, Platform
from app.schemas.llm.context import (
    BrandContext,
    CampaignContext,
    FestivalContext,
    PersonaContext,
    ProductContext,
)


def brand_context(brand: Brand) -> BrandContext:
    tone = brand.tone or {}
    return BrandContext(
        name=brand.name,
        industry=brand.industry,
        website=brand.website or "",
        description=brand.description,
        mission=brand.mission,
        usp=brand.usp,
        formality=tone.get("formality", 50),
        playfulness=tone.get("playfulness", 50),
        tone_notes=tone.get("notes") or "",
        colors=list(brand.colors or []),
        do_words=list(brand.do_words),
        dont_words=list(brand.dont_words),
    )


def product_context(product: Product) -> ProductContext:
    return ProductContext(
        name=product.name,
        category=product.category,
        price_inr=product.price_inr,
        features=list(product.features),
        benefits=list(product.benefits),
        offer=product.offer or "",
        landing_url=product.landing_url or "",
    )


def persona_context(persona: Persona) -> PersonaContext:
    return PersonaContext(
        name=persona.name,
        age_min=persona.age_min,
        age_max=persona.age_max,
        gender=persona.gender or "",
        locations=list(persona.locations),
        income_band=persona.income_band or "",
        interests=list(persona.interests),
        pain_points=list(persona.pain_points),
    )


def build_context(
    campaign: Campaign,
    brand: Brand,
    product: Product | None = None,
    personas: Sequence[Persona] = (),
    voice_examples: Sequence[str] = (),
) -> CampaignContext:
    festivals = [
        FestivalContext(date=f.date, name=f.name, day_number=day, approximate=f.approximate)
        for day, f in festivals_for_campaign(campaign.start_date, campaign.duration_days)
    ]
    return CampaignContext(
        brand=brand_context(brand),
        product=product_context(product) if product else None,
        personas=[persona_context(p) for p in personas],
        name=campaign.name,
        objective=campaign.objective,
        start_date=campaign.start_date,
        end_date=campaign.start_date + timedelta(days=campaign.duration_days - 1),
        duration_days=campaign.duration_days,
        budget_inr=campaign.budget_inr,
        platforms=[Platform(p) for p in campaign.platforms],
        languages=[Language(lang) for lang in campaign.languages],
        key_offer=campaign.key_offer or "",
        extra_instructions=campaign.extra_instructions or "",
        festivals=festivals,
        voice_examples=list(voice_examples),
    )


def rag_query(campaign: Campaign, brand: Brand, product: Product | None) -> str:
    parts = [brand.name, campaign.objective.value, campaign.name, campaign.key_offer or ""]
    if product:
        parts.append(product.name)
    return " ".join(p for p in parts if p)
