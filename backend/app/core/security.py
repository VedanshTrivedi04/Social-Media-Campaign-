"""Password hashing, access JWTs and rotating refresh tokens."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import Unauthorized
from app.models.user import RefreshToken
from app.repositories import users as users_repo

_hasher = PasswordHasher()  # Argon2id with library defaults
# Verified against when an account does not exist, so response timing does not reveal it.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_ttl_min),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise Unauthorized("Invalid or expired access token") from exc


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_opaque_token() -> tuple[str, str]:
    """Return `(raw, sha256)`; only the hash is ever stored."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


async def issue_refresh_token(
    db: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    *,
    family_id: uuid.UUID | None = None,
) -> tuple[str, RefreshToken]:
    raw, digest = new_opaque_token()
    row = RefreshToken(
        user_id=user_id,
        token_hash=digest,
        family_id=family_id or uuid.uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_ttl_days),
    )
    db.add(row)
    await db.flush()
    return raw, row


async def rotate_refresh_token(
    db: AsyncSession, raw: str, settings: Settings
) -> tuple[uuid.UUID, str]:
    """Exchange a refresh token for a new one. Replaying a used token revokes its family."""
    current = await users_repo.lock_refresh_token(db, hash_token(raw))
    if current is None:
        raise Unauthorized("Invalid refresh token")
    if current.revoked_at is not None:
        await users_repo.revoke_family(db, current.user_id, current.family_id)
        # Commit before raising so the revocation survives the failed request.
        await db.commit()
        raise Unauthorized("Refresh token reuse detected; please sign in again")
    if current.expires_at <= datetime.now(UTC):
        raise Unauthorized("Refresh token expired")
    user = await users_repo.get_active(db, current.user_id)
    if user is None:
        raise Unauthorized("Account is not available")
    new_raw, new_row = await issue_refresh_token(
        db, current.user_id, settings, family_id=current.family_id
    )
    current.revoked_at = datetime.now(UTC)
    current.replaced_by = new_row.id
    await db.commit()
    return user.id, new_raw
