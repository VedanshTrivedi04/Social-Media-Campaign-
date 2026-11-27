from __future__ import annotations

from fastapi import APIRouter, Response

from app.api.v1.auth import COOKIE_PATH, REFRESH_COOKIE
from app.api.v1.common import AUTHED, errors
from app.core.deps import DB, ClientIP, CurrentUser, Res
from app.schemas.api.auth import UpdateMeRequest, UserResponse
from app.schemas.api.common import MessageResponse
from app.services import account

router = APIRouter(prefix="/me", tags=["me"])


@router.get(
    "",
    summary="My profile",
    description="Profile, plan and credit balance.",
    response_model=UserResponse,
    responses=errors(*AUTHED),
)
async def get_me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch(
    "",
    summary="Update my profile",
    description="Only the display name can be changed.",
    response_model=UserResponse,
    responses=errors(*AUTHED, "VALIDATION_ERROR"),
)
async def patch_me(body: UpdateMeRequest, user: CurrentUser, db: DB) -> UserResponse:
    updated = await account.update_me(db, user, body.changes())
    return UserResponse.model_validate(updated)


@router.delete(
    "",
    summary="Delete my account",
    description="Ends access immediately; data and files are erased by a background task (DPDP).",
    response_model=MessageResponse,
    responses=errors(*AUTHED),
)
async def delete_me(
    response: Response, user: CurrentUser, resources: Res, db: DB, ip: ClientIP
) -> MessageResponse:
    await account.delete_account(resources, db, user.id, ip)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)
    return MessageResponse(message="Your account has been deleted")
