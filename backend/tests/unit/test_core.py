"""Settings validation, error envelope, headers, health, OpenAPI, rate limits, scrubbing."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.container import Resources
from app.core.errors import RateLimited
from app.core.logging import redact
from app.core.rate_limit import RateLimiter
from app.core.security import hash_password, verify_password
from app.core.sentry import init_sentry, scrub_event
from app.main import create_app
from tests.conftest import World, make_settings

PRODUCTION: dict[str, Any] = {
    "app_env": "prod",
    "debug": False,
    "jwt_secret": "x" * 48,
    "cookie_secure": True,
    "llm_mode": "live",
    "llm_primary": "claude",
    "llm_fallback": "openai",
    "anthropic_api_key": "a",
    "openai_api_key": "o",
    "claude_model_strong": "m1",
    "claude_model_fast": "m2",
    "openai_model_strong": "m3",
    "openai_model_fast": "m4",
    "openai_embedding_model": "e",
    "storage_backend": "s3",
    "s3_access_key": "real",
    "s3_secret_key": "real-secret",
    "razorpay_key_id": "k",
    "razorpay_key_secret": "s",
    "razorpay_webhook_secret": "w",
    "razorpay_plan_id_pro": "p",
    "razorpay_plan_id_agency": "a",
    "email_backend": "resend",
    "resend_api_key": "r",
    "cors_origins": "https://app.example.com",
}


def test_complete_production_settings_boot() -> None:
    assert Settings(_env_file=None, **PRODUCTION).is_prod


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"debug": True}, "DEBUG"),
        ({"jwt_secret": "short"}, "JWT_SECRET"),
        ({"jwt_secret": "dev-only-insecure-jwt-secret-change-me-0123456789"}, "JWT_SECRET"),
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"llm_mode": "fake"}, "LLM_MODE"),
        ({"s3_access_key": "minioadmin"}, "S3_ACCESS_KEY"),
        ({"razorpay_webhook_secret": ""}, "RAZORPAY_WEBHOOK_SECRET"),
        ({"anthropic_api_key": ""}, "ANTHROPIC_API_KEY"),
        ({"claude_model_fast": ""}, "CLAUDE_MODEL_FAST"),
        ({"openai_embedding_model": ""}, "OPENAI_EMBEDDING_MODEL"),
        ({"email_backend": "console"}, "EMAIL_BACKEND"),
        ({"email_backend": "smtp"}, "SMTP_HOST"),
        ({"feature_image_generation": True}, "IMAGE_MODEL"),
        ({"cors_origins": "*"}, "CORS_ORIGINS"),
    ],
)
def test_production_refuses_to_boot(override: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Settings(_env_file=None, **(PRODUCTION | override))


STAGING: dict[str, Any] = {
    "app_env": "staging",
    "jwt_secret": "y" * 44,
    "storage_backend": "s3",
    "s3_access_key": "real",
    "s3_secret_key": "real-secret",
    "cors_origins": "https://app.example.com",
}


def test_staging_boots_without_billing_email_or_live_models() -> None:
    settings = Settings(_env_file=None, **STAGING, llm_mode="fake", email_backend="console")
    assert settings.is_public and not settings.is_prod


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"debug": True}, "DEBUG"),
        ({"jwt_secret": "dev-only-insecure-jwt-secret-change-me-0123456789"}, "JWT_SECRET"),
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"s3_secret_key": "minioadmin"}, "S3_ACCESS_KEY"),
        ({"cors_origins": "*"}, "CORS_ORIGINS"),
    ],
)
def test_staging_still_enforces_security(override: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=f"staging.*{message}"):
        Settings(_env_file=None, **(STAGING | override))


async def test_api_responses_are_never_cacheable(world: World) -> None:
    api = await world.call("GET", "/health", status=200)
    assert api.headers["cache-control"] == "no-store"
    assert "cache-control" not in (await world.client.get("/docs")).headers


@pytest.mark.parametrize("environment", ["staging", "prod"])
def test_database_storage_needs_no_s3_settings(environment: str) -> None:
    values = PRODUCTION if environment == "prod" else STAGING
    without_s3 = {k: v for k, v in values.items() if not k.startswith(("s3_", "storage_"))}
    assert Settings(_env_file=None, **without_s3).storage_backend == "database"


def test_public_api_url_comes_from_render_unless_given() -> None:
    from_render = make_settings(render_external_url="https://api.onrender.com")
    assert from_render.api_base_url == "https://api.onrender.com"
    explicit = make_settings(
        api_base_url="https://api.example.com", render_external_url="https://x.onrender.com"
    )
    assert explicit.api_base_url == "https://api.example.com"
    assert make_settings().api_base_url == "http://localhost:8000"


def test_settings_helpers() -> None:
    settings = Settings(_env_file=None, **PRODUCTION)
    assert settings.model_for("claude", "strong") == "m1"
    assert settings.embedding_model() == "e"
    assert settings.providers_in_use == ["claude", "openai"]
    assert settings.credit_cost("campaign") == 10 and settings.credit_cost("export") == 0


def test_password_hashing() -> None:
    hashed = hash_password("s3cret-password")
    assert verify_password("s3cret-password", hashed)
    assert not verify_password("other", hashed)
    assert not verify_password("anything", None)
    assert not verify_password("anything", "not-a-hash")


def test_log_redaction() -> None:
    event = redact(
        None, "info", {"password": "p", "api_key": "k", "refresh_token": "t", "input_tokens": 5}
    )
    assert event == {
        "password": "[redacted]",
        "api_key": "[redacted]",
        "refresh_token": "[redacted]",
        "input_tokens": 5,
    }


def test_sentry_scrubbing_removes_pii() -> None:
    event: Any = {
        "request": {"data": {"password": "p"}, "cookies": "c", "headers": {}, "url": "/x"},
        "user": {"id": "1", "email": "a@b.c", "ip_address": "1.2.3.4"},
        "exception": {"values": [{"stacktrace": {"frames": [{"vars": {"key": "secret"}}]}}]},
        "breadcrumbs": {"values": []},
    }
    cleaned: Any = scrub_event(event, {})
    assert cleaned == {
        "request": {"url": "/x"},
        "user": {"id": "1"},
        "exception": {"values": [{"stacktrace": {"frames": [{}]}}]},
    }
    assert init_sentry(make_settings()) is False


async def test_health_and_readiness(world: World) -> None:
    assert (await world.call("GET", "/health", status=200)).json()["status"] == "ok"
    ready = (await world.call("GET", "/health/ready", status=200)).json()
    assert ready["checks"] == {"database": "ok", "redis": "ok"}


async def test_readiness_reports_a_dead_dependency(world: World) -> None:
    good = world.resources.redis
    world.resources.redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    try:
        response = await world.call("GET", "/health/ready", status=503)
    finally:
        await world.resources.redis.aclose()
        world.resources.redis = good
    assert response.json() == {"status": "degraded", "checks": {"database": "ok", "redis": "error"}}


async def test_security_headers_request_id_and_cors(world: World) -> None:
    response = await world.call(
        "GET", "/health", headers={"Origin": "http://localhost:5173", "X-Request-ID": "abc-12345"}
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"]
    assert response.headers["x-request-id"] == "abc-12345"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "strict-transport-security" not in response.headers
    other = await world.call("GET", "/health", headers={"Origin": "https://evil.test"})
    assert "access-control-allow-origin" not in other.headers
    generated = await world.call("GET", "/health", headers={"X-Request-ID": "bad id!"})
    assert generated.headers["x-request-id"] != "bad id!"


async def test_hsts_in_production(resources: Resources) -> None:
    app = create_app(Settings(_env_file=None, **PRODUCTION), resources)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://t"
    ) as client:
        response = await client.get("/api/v1/health")
    assert "max-age=" in response.headers["strict-transport-security"]


async def test_unknown_routes_and_methods_use_the_envelope(world: World) -> None:
    missing = await world.call("GET", "/nope", status=404)
    assert missing.json()["error"]["code"] == "NOT_FOUND"
    method = await world.call("PUT", "/health", status=405)
    assert set(method.json()["error"]) == {"code", "message", "details"}


async def test_unhandled_errors_return_internal_without_details(resources: Resources) -> None:
    app = create_app(resources=resources)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://t") as client:
        response = await client.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"
    assert "secret detail" not in response.text


def test_every_operation_is_documented() -> None:
    schema = create_app(make_settings()).openapi()
    operations = [
        (path, method, op) for path, ops in schema["paths"].items() for method, op in ops.items()
    ]
    assert len(operations) >= 70
    for path, method, op in operations:
        where = f"{method.upper()} {path}"
        assert op.get("summary") and op.get("description"), where
        assert "500" in op["responses"], where
        success = next(code for code in op["responses"] if code.startswith("2") or code == "302")
        if success in ("200", "201", "202"):
            assert op["responses"][success].get("content"), where
        if "security" in op:
            assert "401" in op["responses"], where


async def test_docs_page_is_served(world: World) -> None:
    assert (await world.client.get("/docs")).status_code == 200


async def test_auth_endpoints_are_limited_to_ten_per_minute_per_ip(world: World) -> None:
    world.resources.settings.rate_limit_auth_per_min = 10
    body = {"email": "a@example.com", "password": "whatever-1"}
    codes = [(await world.call("POST", "/auth/login", json=body)).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    response = await world.call("POST", "/auth/login", status=429, json=body)
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert 0 < int(response.headers["retry-after"]) <= 60


async def test_generate_endpoints_are_limited_per_user(world: World) -> None:
    world.resources.settings.rate_limit_generate_per_min = 5
    first, second = await world.user("a@example.com"), await world.user("b@example.com")
    body = {"url": "https://example.com"}
    for _ in range(5):
        await world.call("POST", "/brands/autofill", first, status=202, json=body)
    limited = await world.call("POST", "/brands/autofill", first, status=429, json=body)
    assert limited.headers["retry-after"]
    await world.call("POST", "/brands/autofill", second, status=202, json=body)


async def test_general_limit_per_user(world: World) -> None:
    world.resources.settings.rate_limit_general_per_min = 3
    user = await world.user()
    for _ in range(3):
        await world.call("GET", "/me", user, status=200)
    await world.call("GET", "/me", user, status=429)


async def test_rate_limiter_can_be_disabled_and_fails_open(redis: Redis) -> None:
    disabled = RateLimiter(redis, enabled=False)
    for _ in range(3):
        await disabled.hit("x", "k", 1)
    limiter = RateLimiter(redis)
    await limiter.hit("x", "k", 1)
    with pytest.raises(RateLimited):
        await limiter.hit("x", "k", 1)
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    await RateLimiter(dead).hit("x", "k", 0)
    await dead.aclose()
