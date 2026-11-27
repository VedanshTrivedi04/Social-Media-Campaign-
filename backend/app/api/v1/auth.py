from __future__ import annotations

import hmac
import secrets
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Query, Response
from fastapi.responses import RedirectResponse

from app.api.v1.common import errors
from app.core.config import Settings
from app.core.deps import DB, ClientIP, Res, auth_rate_limit
from app.core.errors import Conflict, Unauthorized
from app.integrations.email import send_safely
from app.schemas.api.auth import (
    AccessTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
    UserResponse,
)
from app.schemas.api.common import MessageResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(auth_rate_limit)])

COOKIE_PATH = "/api/v1/auth"
REFRESH_COOKIE = "refresh_token"
OAUTH_COOKIE = "oauth_state"
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.jwt_refresh_ttl_days * 86400,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def _access(session: auth_service.Session, settings: Settings) -> AccessTokenResponse:
    return AccessTokenResponse(
        access_token=session.access_token, expires_in=settings.jwt_access_ttl_min * 60
    )


@router.post(
    "/register",
    status_code=201,
    summary="Create an account",
    description="Creates a Free-plan account and emails a verification link.",
    response_model=UserResponse,
    responses=errors("VALIDATION_ERROR", "CONFLICT", "RATE_LIMITED"),
)
async def register(
    body: RegisterRequest, resources: Res, db: DB, background: BackgroundTasks
) -> UserResponse:
    user, mail = await auth_service.register(
        resources, db, email=body.email, password=body.password, name=body.name
    )
    background.add_task(send_safely, resources.email, mail.to, mail.subject, mail.body)
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.post(
    "/verify",
    summary="Verify an email address",
    description="Consumes the single-use token from the verification email.",
    response_model=MessageResponse,
    responses=errors("VALIDATION_ERROR", "RATE_LIMITED"),
)
async def verify(body: TokenRequest, db: DB) -> MessageResponse:
    await auth_service.verify_email(db, body.token)
    return MessageResponse(message="Email verified")


@router.post(
    "/login",
    summary="Sign in",
    description="Returns an access token and sets the httpOnly refresh cookie.",
    response_model=AccessTokenResponse,
    responses=errors("VALIDATION_ERROR", "UNAUTHORIZED", "RATE_LIMITED"),
)
async def login(
    body: LoginRequest, response: Response, resources: Res, db: DB, ip: ClientIP
) -> AccessTokenResponse:
    session = await auth_service.login(
        resources, db, email=body.email, password=body.password, ip=ip
    )
    _set_refresh_cookie(response, session.refresh_token, resources.settings)
    return _access(session, resources.settings)


@router.post(
    "/refresh",
    summary="Rotate the refresh token",
    description="Issues a new access token and refresh cookie. Reusing an old refresh token "
    "revokes the whole session family.",
    response_model=AccessTokenResponse,
    responses=errors("UNAUTHORIZED", "RATE_LIMITED"),
)
async def refresh(
    response: Response, resources: Res, db: DB, token: RefreshCookie = None
) -> AccessTokenResponse:
    session = await auth_service.refresh(resources, db, token)
    _set_refresh_cookie(response, session.refresh_token, resources.settings)
    return _access(session, resources.settings)


@router.post(
    "/logout",
    summary="Sign out",
    description="Revokes the refresh-token family and clears the cookie.",
    response_model=MessageResponse,
    responses=errors("RATE_LIMITED"),
)
async def logout(response: Response, db: DB, token: RefreshCookie = None) -> MessageResponse:
    await auth_service.logout(db, token)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)
    return MessageResponse(message="Signed out")


@router.post(
    "/forgot-password",
    summary="Request a password reset",
    description="Always succeeds, whether or not the address has an account.",
    response_model=MessageResponse,
    responses=errors("VALIDATION_ERROR", "RATE_LIMITED"),
)
async def forgot_password(
    body: ForgotPasswordRequest, resources: Res, db: DB, background: BackgroundTasks
) -> MessageResponse:
    if mail := await auth_service.forgot_password(resources, db, body.email):
        background.add_task(send_safely, resources.email, mail.to, mail.subject, mail.body)
    return MessageResponse(message="If that account exists, a reset link has been sent")


@router.post(
    "/reset-password",
    summary="Set a new password",
    description="Consumes a single-use reset token and signs out every session.",
    response_model=MessageResponse,
    responses=errors("VALIDATION_ERROR", "RATE_LIMITED"),
)
async def reset_password(body: ResetPasswordRequest, db: DB) -> MessageResponse:
    await auth_service.reset_password(db, body.token, body.password)
    return MessageResponse(message="Password updated")


@router.get(
    "/google/login",
    summary="Start Google sign-in",
    description="Redirects to Google with a state value and PKCE challenge.",
    status_code=302,
    response_class=RedirectResponse,
    response_model=None,
    responses=errors("CONFLICT", "RATE_LIMITED"),
)
async def google_login(resources: Res) -> RedirectResponse:
    settings = resources.settings
    if not settings.google_client_id:
        raise Conflict("Google sign-in is not configured")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    redirect = RedirectResponse(
        resources.google.authorization_url(state, verifier), status_code=302
    )
    redirect.set_cookie(
        OAUTH_COOKIE,
        f"{state}:{verifier}",
        max_age=600,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return redirect


@router.get(
    "/google/callback",
    summary="Finish Google sign-in",
    description="Links by verified email (or creates the account), sets the refresh cookie "
    "and redirects to the frontend, which then calls /auth/refresh.",
    status_code=302,
    response_class=RedirectResponse,
    response_model=None,
    responses=errors("UNAUTHORIZED", "VALIDATION_ERROR", "RATE_LIMITED"),
)
async def google_callback(
    resources: Res,
    db: DB,
    ip: ClientIP,
    code: Annotated[str, Query(max_length=2000)],
    state: Annotated[str, Query(max_length=200)],
    cookie: Annotated[str | None, Cookie(alias=OAUTH_COOKIE)] = None,
) -> RedirectResponse:
    expected, _, verifier = (cookie or "").partition(":")
    if not expected or not hmac.compare_digest(expected.encode(), state.encode()):
        raise Unauthorized("The sign-in session expired; please try again")
    try:
        profile = await resources.google.fetch_profile(code, verifier)
    except Exception as exc:
        raise Unauthorized("Google sign-in failed") from exc
    session = await auth_service.google_sign_in(resources, db, profile, ip)
    redirect = RedirectResponse(f"{resources.settings.frontend_url}/auth/callback", status_code=302)
    _set_refresh_cookie(redirect, session.refresh_token, resources.settings)
    redirect.delete_cookie(OAUTH_COOKIE, path=COOKIE_PATH)
    return redirect
