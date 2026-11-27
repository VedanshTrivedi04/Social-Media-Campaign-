"""Application error hierarchy and the single error envelope used by every response."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = structlog.get_logger(__name__)


class AppError(Exception):
    status_code = 500
    code = "INTERNAL"
    default_message = "Something went wrong"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details or {}
        self.headers = headers
        super().__init__(self.message)


class ValidationFailed(AppError):
    status_code, code, default_message = 422, "VALIDATION_ERROR", "Request validation failed"


class Unauthorized(AppError):
    status_code, code, default_message = 401, "UNAUTHORIZED", "Authentication required"


class EmailNotVerified(AppError):
    status_code, code = 403, "EMAIL_NOT_VERIFIED"
    default_message = "Verify your email address to continue"


class NotFound(AppError):
    status_code, code = 404, "NOT_FOUND"

    def __init__(self, resource: str = "resource", message: str | None = None) -> None:
        super().__init__(message or f"{resource.replace('_', ' ').capitalize()} not found")


class Conflict(AppError):
    status_code, code, default_message = 409, "CONFLICT", "Conflicting request"


class CreditsExhausted(AppError):
    status_code, code, default_message = 402, "CREDITS_EXHAUSTED", "Not enough credits"


class PlanLimit(AppError):
    status_code, code, default_message = 402, "PLAN_LIMIT", "Your plan limit has been reached"


class RateLimited(AppError):
    status_code, code, default_message = 429, "RATE_LIMITED", "Too many requests"


class GenerationFailed(AppError):
    status_code, code, default_message = 500, "GENERATION_FAILED", "Generation failed"


def error_envelope(
    code: str, message: str, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def _response(
    status: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=jsonable_encoder(error_envelope(code, message, details)),
        headers=headers,
    )


async def _app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101
    return _response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def _validation_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # `input` and `ctx` can echo passwords or contain non-serialisable objects.
    errors = [
        {"loc": [str(p) for p in e["loc"]], "msg": e["msg"], "type": e["type"]}
        for e in exc.errors()
    ]
    return _response(422, "VALIDATION_ERROR", "Request validation failed", {"errors": errors})


async def _http_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    codes = {401: "UNAUTHORIZED", 404: "NOT_FOUND", 405: "NOT_FOUND", 409: "CONFLICT"}
    codes |= {422: "VALIDATION_ERROR", 429: "RATE_LIMITED"}
    code = codes.get(exc.status_code, "VALIDATION_ERROR" if exc.status_code < 500 else "INTERNAL")
    headers = dict(exc.headers) if exc.headers else None
    return _response(exc.status_code, code, str(exc.detail), headers=headers)


async def _unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_exception", error_type=type(exc).__name__, exc_info=exc)
    return _response(500, "INTERNAL", "Something went wrong")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
