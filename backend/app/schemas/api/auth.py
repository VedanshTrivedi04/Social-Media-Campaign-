from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import EmailStr, Field, StringConstraints

from app.models.enums import AuthProvider, PlanCode
from app.schemas.api.common import PatchRequest, Request, Response, ShortStr

Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=8, max_length=128)]
OpaqueToken = Annotated[str, StringConstraints(min_length=10, max_length=200)]


class RegisterRequest(Request):
    # Passwords must not be trimmed, so whitespace stripping is off for this model.
    model_config = {"extra": "forbid", "str_strip_whitespace": False}

    email: EmailStr
    password: Password
    name: ShortStr


class TokenRequest(Request):
    token: OpaqueToken


class LoginRequest(Request):
    model_config = {"extra": "forbid", "str_strip_whitespace": False}

    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class ForgotPasswordRequest(Request):
    email: EmailStr


class ResetPasswordRequest(Request):
    model_config = {"extra": "forbid", "str_strip_whitespace": False}

    token: OpaqueToken
    password: Password


class AccessTokenResponse(Response):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int = Field(description="Lifetime in seconds")


class PlanResponse(Response):
    code: PlanCode
    name: str
    price_inr: int
    monthly_credits: int
    max_brands: int
    max_campaigns_per_month: int
    features: dict[str, Any]


class UserResponse(Response):
    id: uuid.UUID
    email: str
    name: str
    auth_provider: AuthProvider
    is_verified: bool
    plan: PlanResponse
    credits_balance: int
    credits_reset_at: datetime
    created_at: datetime


class UpdateMeRequest(PatchRequest):
    name: ShortStr | None = None


class LedgerEntry(Response):
    id: uuid.UUID
    delta: int
    reason: str
    job_id: uuid.UUID | None
    balance_after: int
    created_at: datetime


class TokenUsage(Response):
    input_tokens: int
    output_tokens: int
    cost_usd: float


class UsageResponse(Response):
    credits_balance: int
    monthly_credits: int
    credits_reset_at: datetime
    plan_code: PlanCode
    tokens_this_month: TokenUsage
    ledger: list[LedgerEntry]
    next_cursor: str | None
