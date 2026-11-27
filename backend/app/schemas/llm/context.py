"""Internal context handed to the prompts (never produced by a model)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.models.enums import Language, Objective, Platform


class BrandContext(BaseModel):
    name: str
    industry: str = ""
    website: str = ""
    description: str = ""
    mission: str = ""
    usp: str = ""
    formality: int = 50
    playfulness: int = 50
    tone_notes: str = ""
    colors: list[str] = Field(default_factory=list)
    do_words: list[str] = Field(default_factory=list)
    dont_words: list[str] = Field(default_factory=list)


class ProductContext(BaseModel):
    name: str
    category: str = ""
    price_inr: int | None = None
    features: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    offer: str = ""
    landing_url: str = ""


class PersonaContext(BaseModel):
    name: str
    age_min: int | None = None
    age_max: int | None = None
    gender: str = ""
    locations: list[str] = Field(default_factory=list)
    income_band: str = ""
    interests: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)


class FestivalContext(BaseModel):
    date: date
    name: str
    day_number: int
    approximate: bool = False


class CampaignContext(BaseModel):
    brand: BrandContext
    product: ProductContext | None = None
    personas: list[PersonaContext] = Field(default_factory=list)
    name: str
    objective: Objective
    start_date: date
    end_date: date
    duration_days: int
    budget_inr: int
    platforms: list[Platform]
    languages: list[Language]
    key_offer: str = ""
    extra_instructions: str = ""
    festivals: list[FestivalContext] = Field(default_factory=list)
    voice_examples: list[str] = Field(default_factory=list)

    @property
    def claim_source(self) -> str:
        """Text the brand itself supplied. A claim found here may be repeated."""
        parts = [self.brand.description, self.brand.mission, self.brand.usp, self.key_offer]
        parts.extend(self.brand.do_words)
        if self.product:
            parts.extend([self.product.name, self.product.offer])
            parts.extend(self.product.features + self.product.benefits)
        return "\n".join(p for p in parts if p)
