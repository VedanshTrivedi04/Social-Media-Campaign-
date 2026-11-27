from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.models.enums import Objective, SubscriptionStatus
from app.schemas.api.common import Request, ShortStr, Timestamped


class SubscribeRequest(Request):
    plan_code: Literal["pro", "agency"]


class SubscribeResponse(BaseModel):
    subscription_id: str
    razorpay_key_id: str
    short_url: str | None
    status: SubscriptionStatus


class CancelResponse(BaseModel):
    subscription_id: str
    status: SubscriptionStatus
    current_period_end: datetime | None
    message: str


class WebhookResponse(BaseModel):
    status: Literal["processed", "duplicate", "ignored"]


class TemplateCreate(Request):
    name: ShortStr


class TemplateResponse(Timestamped):
    user_id: uuid.UUID | None
    name: str
    objective: Objective
    config: dict[str, Any]


class HealthResponse(BaseModel):
    status: str
    checks: dict[str, str] = {}
