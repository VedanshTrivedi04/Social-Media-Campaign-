"""Sentry initialisation with PII scrubbing."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sentry_sdk

from app.core.config import Settings

if TYPE_CHECKING:
    from sentry_sdk.types import Event, Hint


def scrub_event(event: Event, _: Hint) -> Event | None:
    """Drop request bodies, cookies, headers, query strings, user PII and local variables."""
    data: dict[str, Any] = event  # type: ignore[assignment]
    request = data.get("request")
    if isinstance(request, dict):
        for key in ("data", "cookies", "headers", "query_string", "env"):
            request.pop(key, None)
    user = data.get("user")
    if isinstance(user, dict):
        data["user"] = {"id": user.get("id")}
    for exception in (data.get("exception") or {}).get("values", []):
        for frame in (exception.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)
    data.pop("breadcrumbs", None)
    return event


def init_sentry(settings: Settings) -> bool:
    if not settings.sentry_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        before_send=scrub_event,
    )
    return True
