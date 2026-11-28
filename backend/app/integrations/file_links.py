"""Signed, expiring links to files kept in the database (the equivalent of presigned URLs)."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Literal

import jwt

from app.core.config import Settings
from app.core.errors import Unauthorized

Action = Literal["put", "get"]


def _signing_key(settings: Settings) -> bytes:
    # A separate key, so a file link can never be accepted as an access token or vice versa.
    secret = settings.jwt_secret.get_secret_value().encode()
    return hmac.new(secret, b"file-links", hashlib.sha256).digest()


def create_url(settings: Settings, action: Action, key: str, ttl: int, **claims: str | int) -> str:
    payload = {"act": action, "key": key, "exp": int(time.time()) + ttl, **claims}
    token = jwt.encode(payload, _signing_key(settings), algorithm="HS256")
    return f"{settings.api_base_url.rstrip('/')}/api/v1/files?token={token}"


def read_token(settings: Settings, token: str, action: Action) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            _signing_key(settings),
            algorithms=["HS256"],
            options={"require": ["act", "key", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise Unauthorized("This file link is invalid or has expired") from exc
    if payload["act"] != action:
        raise Unauthorized("This file link is invalid or has expired")
    return payload
