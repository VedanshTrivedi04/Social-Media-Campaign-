"""OpenAPI error documentation and shared query parameters."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Query

from app.core.errors import error_envelope
from app.repositories.pagination import DEFAULT_LIMIT, MAX_LIMIT
from app.schemas.api.common import ErrorEnvelope

_ERRORS: dict[str, tuple[int, str]] = {
    "VALIDATION_ERROR": (422, "Request validation failed"),
    "UNAUTHORIZED": (401, "Authentication required"),
    "EMAIL_NOT_VERIFIED": (403, "Verify your email address to continue"),
    "NOT_FOUND": (404, "Resource not found"),
    "CONFLICT": (409, "Conflicting request"),
    "CREDITS_EXHAUSTED": (402, "Not enough credits"),
    "PLAN_LIMIT": (402, "Your plan limit has been reached"),
    "RATE_LIMITED": (429, "Too many requests"),
    "GENERATION_FAILED": (500, "Generation failed"),
    "INTERNAL": (500, "Something went wrong"),
}


def errors(*codes: str) -> dict[int | str, dict[str, Any]]:
    """`responses=` entries. Codes sharing a status are documented together."""
    grouped: dict[int, list[str]] = {}
    for code in (*codes, "INTERNAL"):
        grouped.setdefault(_ERRORS[code][0], []).append(code)
    return {
        status: {
            "model": ErrorEnvelope,
            "description": " or ".join(names),
            "content": {
                "application/json": {
                    "examples": {
                        name: {"value": error_envelope(name, _ERRORS[name][1])} for name in names
                    }
                }
            },
        }
        for status, names in grouped.items()
    }


# Documented on every authenticated route.
AUTHED = ("UNAUTHORIZED", "RATE_LIMITED")
OWNED = (*AUTHED, "NOT_FOUND", "VALIDATION_ERROR")
LISTING = (*AUTHED, "VALIDATION_ERROR")
JOB = (*OWNED, "EMAIL_NOT_VERIFIED", "CREDITS_EXHAUSTED", "CONFLICT", "GENERATION_FAILED")

Cursor = Annotated[str | None, Query(description="Cursor from the previous page", max_length=200)]
Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT, description="Page size")]
PAGE_SIZE = DEFAULT_LIMIT
