from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.common import LISTING, PAGE_SIZE, Cursor, Limit, errors
from app.core.deps import DB, CurrentUser
from app.schemas.api.auth import LedgerEntry, TokenUsage, UsageResponse
from app.services import account

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get(
    "",
    summary="Credits and usage",
    description="Credit balance, a page of the credit ledger and this month's LLM tokens.",
    response_model=UsageResponse,
    responses=errors(*LISTING),
)
async def get_usage(
    user: CurrentUser, db: DB, cursor: Cursor = None, limit: Limit = PAGE_SIZE
) -> UsageResponse:
    data = await account.usage(db, user, cursor=cursor, limit=limit)
    return UsageResponse(
        credits_balance=data.user.credits_balance,
        monthly_credits=data.user.plan.monthly_credits,
        credits_reset_at=data.user.credits_reset_at,
        plan_code=data.user.plan.code,
        tokens_this_month=TokenUsage(
            input_tokens=data.input_tokens,
            output_tokens=data.output_tokens,
            cost_usd=data.cost_usd,
        ),
        ledger=[LedgerEntry.model_validate(e) for e in data.ledger.items],
        next_cursor=data.ledger.next_cursor,
    )
