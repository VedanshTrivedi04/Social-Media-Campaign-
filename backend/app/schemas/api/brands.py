from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import Language
from app.schemas.api.common import (
    HttpUrlStr,
    Item,
    LongText,
    PatchRequest,
    Request,
    ShortStr,
    Timestamped,
    Word,
)

HexColor = Annotated[str, StringConstraints(pattern=r"^#(?:[0-9a-fA-F]{3}){1,2}$")]
Words = Annotated[list[Word], Field(max_length=100)]
Items = Annotated[list[Item], Field(max_length=50)]


class Tone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    formality: int = Field(50, ge=0, le=100)
    playfulness: int = Field(50, ge=0, le=100)
    notes: Annotated[str, StringConstraints(max_length=2000)] = ""


class BrandCreate(Request):
    name: ShortStr
    industry: Annotated[str, StringConstraints(max_length=120)] = ""
    website: HttpUrlStr | None = None
    description: LongText = ""
    mission: LongText = ""
    usp: LongText = ""
    tone: Tone = Field(default_factory=Tone)
    colors: Annotated[list[HexColor], Field(max_length=12)] = Field(default_factory=list)
    logo_asset_id: uuid.UUID | None = None
    do_words: Words = Field(default_factory=list)
    dont_words: Words = Field(default_factory=list)
    language_default: Language = Language.english


class BrandUpdate(PatchRequest):
    name: ShortStr | None = None
    industry: Annotated[str, StringConstraints(max_length=120)] | None = None
    website: HttpUrlStr | None = None
    description: LongText | None = None
    mission: LongText | None = None
    usp: LongText | None = None
    tone: Tone | None = None
    colors: Annotated[list[HexColor], Field(max_length=12)] | None = None
    logo_asset_id: uuid.UUID | None = None
    do_words: Words | None = None
    dont_words: Words | None = None
    language_default: Language | None = None


class BrandResponse(Timestamped):
    name: str
    industry: str
    website: str | None
    description: str
    mission: str
    usp: str
    tone: Tone
    colors: list[str]
    logo_asset_id: uuid.UUID | None
    do_words: list[str]
    dont_words: list[str]
    language_default: Language


class AutofillRequest(Request):
    url: HttpUrlStr


class VoiceSamplesRequest(Request):
    texts: Annotated[
        list[Annotated[str, StringConstraints(min_length=10, max_length=20000)]],
        Field(min_length=1, max_length=50),
    ]


class _AgeRange(BaseModel):
    @model_validator(mode="after")
    def check_ages(self) -> _AgeRange:
        low, high = getattr(self, "age_min", None), getattr(self, "age_max", None)
        if low is not None and high is not None and low > high:
            raise ValueError("age_min must not be greater than age_max")
        return self


Age = Annotated[int, Field(ge=13, le=100)]


class PersonaCreate(Request, _AgeRange):
    name: ShortStr
    age_min: Age | None = None
    age_max: Age | None = None
    gender: Annotated[str, StringConstraints(max_length=40)] | None = None
    locations: Items = Field(default_factory=list)
    income_band: Annotated[str, StringConstraints(max_length=80)] | None = None
    interests: Items = Field(default_factory=list)
    pain_points: Items = Field(default_factory=list)


class PersonaUpdate(PatchRequest, _AgeRange):
    name: ShortStr | None = None
    age_min: Age | None = None
    age_max: Age | None = None
    gender: Annotated[str, StringConstraints(max_length=40)] | None = None
    locations: Items | None = None
    income_band: Annotated[str, StringConstraints(max_length=80)] | None = None
    interests: Items | None = None
    pain_points: Items | None = None


class PersonaResponse(Timestamped):
    brand_id: uuid.UUID
    name: str
    age_min: int | None
    age_max: int | None
    gender: str | None
    locations: list[str]
    income_band: str | None
    interests: list[str]
    pain_points: list[str]


Price = Annotated[int, Field(ge=0, le=1_000_000_000)]
ImageIds = Annotated[list[uuid.UUID], Field(max_length=20)]


class ProductCreate(Request):
    name: ShortStr
    category: Annotated[str, StringConstraints(max_length=120)] = ""
    price_inr: Price | None = None
    features: Items = Field(default_factory=list)
    benefits: Items = Field(default_factory=list)
    offer: Item | None = None
    image_asset_ids: ImageIds = Field(default_factory=list)
    landing_url: HttpUrlStr | None = None


class ProductUpdate(PatchRequest):
    name: ShortStr | None = None
    category: Annotated[str, StringConstraints(max_length=120)] | None = None
    price_inr: Price | None = None
    features: Items | None = None
    benefits: Items | None = None
    offer: Item | None = None
    image_asset_ids: ImageIds | None = None
    landing_url: HttpUrlStr | None = None


class ProductResponse(Timestamped):
    brand_id: uuid.UUID
    name: str
    category: str
    price_inr: int | None
    features: list[str]
    benefits: list[str]
    offer: str | None
    image_asset_ids: list[uuid.UUID]
    landing_url: str | None


class CompetitorCreate(Request):
    name: ShortStr
    url: HttpUrlStr | None = None
    notes: LongText = ""


class CompetitorUpdate(PatchRequest):
    name: ShortStr | None = None
    url: HttpUrlStr | None = None
    notes: LongText | None = None


class CompetitorResponse(Timestamped):
    brand_id: uuid.UUID
    name: str
    url: str | None
    notes: str
