from __future__ import annotations

from pydantic import Field

from app.schemas.llm.base import LLMModel


class QualityScore(LLMModel):
    total: int = Field(ge=0, le=100)
    hook: int = Field(ge=0, le=100)
    readability: int = Field(ge=0, le=100)
    cta_clarity: int = Field(ge=0, le=100)
    brand_fit: int = Field(ge=0, le=100)
    compliance: int = Field(ge=0, le=100)
    suggestions: list[str]


class EvalJudgement(LLMModel):
    """Used by evals/run.py only."""

    score: float = Field(ge=0, le=10)
    reasons: list[str]
