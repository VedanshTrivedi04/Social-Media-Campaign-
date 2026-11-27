"""Registration, sign-in, email verification, password reset and Google sign-in."""

from __future__ import annotations

import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import Settings
from app.core.container import Resources
from app.core.errors import Conflict, Unauthorized, ValidationFailed
from app.integrations.google_oauth import GoogleProfile
from app.models import EmailToken, User
from app.models.enums import AuthProvider, EmailTokenPurpose, PlanCode
from app.repositories import billing as billing_repo
from app.repositories import users as users_repo
from app.services import credits


def add_month(moment: datetime) -> datetime:
    year, month = moment.year + moment.month // 12, moment.month % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


@dataclass(frozen=True)
class Outbound:
    """An email to send after the response, so delivery never blocks the request."""

    to: str
    subject: str
    body: str


@dataclass(frozen=True)
class Session:
    user_id: uuid.UUID
    access_token: str
    refresh_token: str


async def create_user(
    db: AsyncSession,
    *,
    email: str,
    name: str,
    password_hash: str | None,
    provider: AuthProvider,
    verified: bool = False,
    google_sub: str | None = None,
) -> User:
    plan = await billing_repo.get_plan_by_code(db, PlanCode.free)
    if plan is None:
        raise RuntimeError("Plans are not seeded; run `make seed`")
    user = User(
        id=uuid.uuid4(),
        email=email.lower(),
        name=name,
        password_hash=password_hash,
        auth_provider=provider,
        google_sub=google_sub,
        is_verified=verified,
        plan=plan,
        credits_balance=0,
        credits_reset_at=add_month(datetime.now(UTC)),
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("An account with this email already exists") from exc
    credits.set_balance(db, user, plan.monthly_credits, "signup_grant")
    return user


async def _email_token(
    db: AsyncSession, user_id: uuid.UUID, purpose: EmailTokenPurpose, lifetime: timedelta
) -> str:
    await users_repo.invalidate_email_tokens(db, user_id, purpose)
    raw, digest = security.new_opaque_token()
    db.add(
        EmailToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=digest,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    return raw


async def register(
    resources: Resources, db: AsyncSession, *, email: str, password: str, name: str
) -> tuple[User, Outbound]:
    if await users_repo.get_by_email(db, email):
        raise Conflict("An account with this email already exists")
    user = await create_user(
        db,
        email=email,
        name=name.strip(),
        password_hash=security.hash_password(password),
        provider=AuthProvider.email,
    )
    settings = resources.settings
    raw = await _email_token(
        db, user.id, EmailTokenPurpose.verify, timedelta(hours=settings.email_verify_ttl_hours)
    )
    users_repo.add_audit(db, user.id, "register", "user", user.id)
    await db.commit()
    link = f"{settings.frontend_url}/verify?token={raw}"
    return user, Outbound(user.email, "Verify your email", f"Confirm your email address:\n{link}")


async def _consume_token(db: AsyncSession, raw: str, purpose: EmailTokenPurpose) -> User:
    token = await users_repo.lock_email_token(db, security.hash_token(raw), purpose)
    if token is None or token.used_at is not None or token.expires_at <= datetime.now(UTC):
        raise ValidationFailed("This link is invalid or has expired")
    user = await users_repo.get_active(db, token.user_id)
    if user is None:
        raise ValidationFailed("This link is invalid or has expired")
    token.used_at = datetime.now(UTC)
    return user


async def verify_email(db: AsyncSession, raw: str) -> None:
    user = await _consume_token(db, raw, EmailTokenPurpose.verify)
    user.is_verified = True
    await db.commit()


async def _start_session(db: AsyncSession, user: User, settings: Settings) -> Session:
    refresh, _ = await security.issue_refresh_token(db, user.id, settings)
    user.last_login_at = datetime.now(UTC)
    return Session(user.id, security.create_access_token(user.id, settings), refresh)


async def login(
    resources: Resources, db: AsyncSession, *, email: str, password: str, ip: str
) -> Session:
    user = await users_repo.get_by_email(db, email)
    if not security.verify_password(password, user.password_hash if user else None) or not user:
        raise Unauthorized("Incorrect email or password")
    session = await _start_session(db, user, resources.settings)
    users_repo.add_audit(db, user.id, "login", "user", user.id, {"method": "password"}, ip)
    await db.commit()
    return session


async def refresh(resources: Resources, db: AsyncSession, raw: str | None) -> Session:
    if not raw:
        raise Unauthorized("Missing refresh token")
    user_id, new_refresh = await security.rotate_refresh_token(db, raw, resources.settings)
    access = security.create_access_token(user_id, resources.settings)
    return Session(user_id, access, new_refresh)


async def logout(db: AsyncSession, raw: str | None) -> None:
    if raw:
        token = await users_repo.lock_refresh_token(db, security.hash_token(raw))
        if token is not None:
            await users_repo.revoke_family(db, token.user_id, token.family_id)
        await db.commit()


async def forgot_password(resources: Resources, db: AsyncSession, email: str) -> Outbound | None:
    """Callers always answer the same way, so this does not reveal which emails exist."""
    user = await users_repo.get_by_email(db, email)
    if user is None:
        return None
    settings = resources.settings
    raw = await _email_token(
        db, user.id, EmailTokenPurpose.reset, timedelta(minutes=settings.password_reset_ttl_min)
    )
    await db.commit()
    link = f"{settings.frontend_url}/reset-password?token={raw}"
    return Outbound(
        user.email,
        "Reset your password",
        f"This link works once and expires in {settings.password_reset_ttl_min} minutes:\n{link}",
    )


async def reset_password(db: AsyncSession, raw: str, password: str) -> None:
    user = await _consume_token(db, raw, EmailTokenPurpose.reset)
    user.password_hash = security.hash_password(password)
    user.is_verified = True  # receiving the link proves control of the address
    await users_repo.revoke_all_refresh_tokens(db, user.id)
    users_repo.add_audit(db, user.id, "password_reset", "user", user.id)
    await db.commit()


async def google_sign_in(
    resources: Resources, db: AsyncSession, profile: GoogleProfile, ip: str
) -> Session:
    """Find by Google id, else link by verified email, else create."""
    if not profile.email_verified:
        raise Unauthorized("Your Google email address is not verified")
    user = await users_repo.get_by_google_sub(db, profile.sub)
    if user is None:
        user = await users_repo.get_by_email(db, profile.email)
        if user is not None:
            if not user.is_verified:
                # Whoever set this password never proved they own the address.
                user.password_hash = None
                await users_repo.revoke_all_refresh_tokens(db, user.id)
                user.auth_provider = AuthProvider.google
            user.google_sub = profile.sub
            user.is_verified = True
        else:
            user = await create_user(
                db,
                email=profile.email,
                name=profile.name[:120],
                password_hash=None,
                provider=AuthProvider.google,
                verified=True,
                google_sub=profile.sub,
            )
    session = await _start_session(db, user, resources.settings)
    users_repo.add_audit(db, user.id, "login", "user", user.id, {"method": "google"}, ip)
    await db.commit()
    return session
