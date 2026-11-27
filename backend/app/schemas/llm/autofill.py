from __future__ import annotations

from pydantic import Field

from app.models.enums import Language
from app.schemas.llm.base import LLMModel


class SuggestedTone(LLMModel):
    formality: int = Field(ge=0, le=100)
    playfulness: int = Field(ge=0, le=100)
    notes: str


class BrandAutofill(LLMModel):
    name: str
    industry: str
    description: str
    mission: str
    usp: str
    tone: SuggestedTone
    colors: list[str]
    do_words: list[str]
    dont_words: list[str]
    language_default: Language
    confidence: float = Field(ge=0, le=1)
