from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.api.v1.common import AUTHED, errors
from app.core.deps import DB, CurrentUser, Res, VerifiedUser
from app.models.enums import PlanCode
from app.schemas.api.auth import PlanResponse
from app.schemas.api.billing import (
    CancelResponse,
    SubscribeRequest,
    SubscribeResponse,
    WebhookResponse,
)
from app.services import billing as billing_service

router = APIRouter(tags=["billing"])


@router.get(
    "/plans",
    summary="List plans",
    description="Public pricing and limits.",
    response_model=list[PlanResponse],
    responses=errors(),
)
async def plans(db: DB) -> list[PlanResponse]:
    return [PlanResponse.model_validate(p) for p in await billing_service.list_plans(db)]


@router.post(
    "/billing/subscribe",
    status_code=201,
    summary="Start a subscription",
    description="Creates a Razorpay subscription. The plan changes when Razorpay confirms "
    "payment through the webhook.",
    response_model=SubscribeResponse,
    responses=errors(*AUTHED, "VALIDATION_ERROR", "EMAIL_NOT_VERIFIED", "CONFLICT"),
)
async def subscribe(
    body: SubscribeRequest, user: VerifiedUser, resources: Res, db: DB
) -> SubscribeResponse:
    subscription, short_url = await billing_service.subscribe(
        resources, db, user, PlanCode(body.plan_code)
    )
    return SubscribeResponse(
        subscription_id=subscription.razorpay_subscription_id,
        razorpay_key_id=resources.settings.razorpay_key_id,
        short_url=short_url,
        status=subscription.status,
    )


@router.post(
    "/billing/cancel",
    summary="Cancel my subscription",
    description="Takes effect at the end of the paid period.",
    response_model=CancelResponse,
    responses=errors(*AUTHED, "NOT_FOUND"),
)
async def cancel(user: CurrentUser, resources: Res, db: DB) -> CancelResponse:
    subscription = await billing_service.cancel(resources, db, user)
    return CancelResponse(
        subscription_id=subscription.razorpay_subscription_id,
        status=subscription.status,
        current_period_end=subscription.current_period_end,
        message="Your subscription will not renew",
    )


@router.post(
    "/billing/webhook",
    summary="Razorpay webhook",
    description="Verified by HMAC signature and processed once per event id.",
    response_model=WebhookResponse,
    responses=errors("UNAUTHORIZED", "VALIDATION_ERROR"),
)
async def webhook(
    request: Request,
    resources: Res,
    db: DB,
    signature: Annotated[str, Header(alias="X-Razorpay-Signature")] = "",
    event_id: Annotated[str | None, Header(alias="X-Razorpay-Event-Id")] = None,
) -> WebhookResponse:
    outcome = await billing_service.handle_webhook(
        resources, db, await request.body(), signature, event_id
    )
    return WebhookResponse(status=outcome)
