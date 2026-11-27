from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import jwt
from sqlalchemy import select

from app.integrations.google_oauth import GoogleProfile
from app.models import AuditLog, EmailToken, RefreshToken, User
from tests.conftest import PASSWORD, World

NEW = {"email": "Ravi@Example.com", "password": "a-long-password", "name": "Ravi"}
CREDENTIALS = {"email": "ravi@example.com", "password": "a-long-password"}


async def register(world: World) -> dict[str, object]:
    return (await world.call("POST", "/auth/register", status=201, json=NEW)).json()


async def login(world: World, **overrides: str) -> str:
    response = await world.call("POST", "/auth/login", status=200, json=CREDENTIALS | overrides)
    token: str = response.json()["access_token"]
    return token


async def refresh_with(world: World, token: str, status: int) -> str:
    world.client.cookies.clear()
    response = await world.call(
        "POST", "/auth/refresh", status=status, headers={"Cookie": f"refresh_token={token}"}
    )
    return response.cookies.get("refresh_token", "")


async def test_register_verify_login_me(world: World) -> None:
    user = await register(world)
    assert user["email"] == "ravi@example.com"
    assert user["is_verified"] is False
    assert user["plan"]["code"] == "free"  # type: ignore[index]
    assert user["credits_balance"] == 20
    assert "password" not in str(user)
    async with world.resources.sessions() as db:
        row = await db.scalar(select(User).where(User.email == "ravi@example.com"))
        assert row is not None and row.password_hash is not None
        assert row.password_hash.startswith("$argon2id$")
        token_row = await db.scalar(select(EmailToken).where(EmailToken.user_id == row.id))
    token = world.resources.email.last_token()  # type: ignore[attr-defined]
    assert token_row is not None and token_row.token_hash != token  # only the hash is stored

    await world.call("POST", "/auth/verify", status=200, json={"token": token})
    await world.call("POST", "/auth/verify", status=422, json={"token": token})

    response = await world.call("POST", "/auth/login", status=200, json=CREDENTIALS)
    cookie = response.headers["set-cookie"].lower()
    for attribute in ("httponly", "secure", "samesite=lax", "path=/api/v1/auth"):
        assert attribute in cookie
    access = response.json()["access_token"]
    claims = jwt.decode(
        access, world.resources.settings.jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert {"sub", "exp", "iat", "jti"} <= set(claims)
    assert claims["exp"] - claims["iat"] == 15 * 60
    me = (
        await world.call("GET", "/me", status=200, headers={"Authorization": f"Bearer {access}"})
    ).json()
    assert me["is_verified"] is True
    async with world.resources.sessions() as db:
        actions = set(await db.scalars(select(AuditLog.action)))
    assert {"register", "login"} <= actions


async def test_register_validation_and_duplicates(world: World) -> None:
    for bad in (
        NEW | {"password": "zq7!x"},
        NEW | {"email": "nope"},
        NEW | {"name": "   "},
        NEW | {"is_verified": True},
    ):
        response = await world.call("POST", "/auth/register", status=422, json=bad)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
        assert bad["password"] not in response.text
    await register(world)
    response = await world.call(
        "POST", "/auth/register", status=409, json=NEW | {"email": "RAVI@example.com"}
    )
    assert response.json()["error"]["code"] == "CONFLICT"


async def test_login_failures_look_identical(world: World) -> None:
    await register(world)
    wrong = await world.call(
        "POST", "/auth/login", status=401, json=CREDENTIALS | {"password": "nope-nope"}
    )
    unknown = await world.call(
        "POST", "/auth/login", status=401, json=CREDENTIALS | {"email": "who@example.com"}
    )
    assert wrong.json() == unknown.json()
    await world.call("POST", "/auth/login", status=422, json={"email": "ravi@example.com"})


async def test_bad_access_tokens_are_rejected(world: World) -> None:
    user = await world.user()
    secret = world.resources.settings.jwt_secret.get_secret_value()
    now = datetime.now(UTC)
    base = {"sub": str(user.id), "iat": now, "jti": "x"}
    for token in (
        "garbage",
        jwt.encode(base | {"exp": now - timedelta(seconds=1)}, secret, algorithm="HS256"),
        jwt.encode(base | {"exp": now + timedelta(minutes=5)}, "k" * 40, algorithm="HS256"),
        jwt.encode(base, secret, algorithm="HS256"),
    ):
        response = await world.call(
            "GET", "/me", status=401, headers={"Authorization": f"Bearer {token}"}
        )
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
    await world.call("GET", "/me", status=401)


async def test_refresh_rotates_and_reuse_revokes_the_family(world: World) -> None:
    await register(world)
    first = (await world.call("POST", "/auth/login", json=CREDENTIALS)).cookies["refresh_token"]
    other_session = (await world.call("POST", "/auth/login", json=CREDENTIALS)).cookies[
        "refresh_token"
    ]

    second = await refresh_with(world, first, 200)
    third = await refresh_with(world, second, 200)
    assert len({first, second, third}) == 3

    await refresh_with(world, first, 401)  # replay of a rotated token
    await refresh_with(world, third, 401)  # ... kills the newest token in that family
    await refresh_with(world, other_session, 200)  # but not an unrelated sign-in

    async with world.resources.sessions() as db:
        hashes = set(await db.scalars(select(RefreshToken.token_hash)))
    assert not hashes & {first, second, third}


async def test_refresh_without_or_with_unknown_cookie(world: World) -> None:
    await world.call("POST", "/auth/refresh", status=401)
    await refresh_with(world, "x" * 64, 401)


async def test_expired_refresh_token(world: World) -> None:
    await register(world)
    token = (await world.call("POST", "/auth/login", json=CREDENTIALS)).cookies["refresh_token"]
    async with world.resources.sessions() as db:
        for row in await db.scalars(select(RefreshToken)):
            row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
    await refresh_with(world, token, 401)


async def test_logout_revokes_the_family(world: World) -> None:
    await register(world)
    token = (await world.call("POST", "/auth/login", json=CREDENTIALS)).cookies["refresh_token"]
    rotated = await refresh_with(world, token, 200)
    world.client.cookies.clear()

    response = await world.call(
        "POST", "/auth/logout", status=200, headers={"Cookie": f"refresh_token={rotated}"}
    )
    assert 'refresh_token=""' in response.headers["set-cookie"]
    await refresh_with(world, rotated, 401)
    await world.call("POST", "/auth/logout", status=200)


async def test_password_reset_is_single_use_and_signs_out(world: World) -> None:
    await register(world)
    session = (await world.call("POST", "/auth/login", json=CREDENTIALS)).cookies["refresh_token"]
    email = world.resources.email

    unknown = await world.call(
        "POST", "/auth/forgot-password", status=200, json={"email": "who@example.com"}
    )
    sent = len(email.outbox)  # type: ignore[attr-defined]
    known = await world.call(
        "POST", "/auth/forgot-password", status=200, json={"email": "ravi@example.com"}
    )
    assert unknown.json() == known.json()
    assert len(email.outbox) == sent + 1  # type: ignore[attr-defined]
    token = email.last_token()  # type: ignore[attr-defined]

    await world.call(
        "POST", "/auth/reset-password", status=422, json={"token": token, "password": "short"}
    )
    new = {"token": token, "password": "brand-new-password"}
    await world.call("POST", "/auth/reset-password", status=200, json=new)
    await world.call("POST", "/auth/reset-password", status=422, json=new)
    await refresh_with(world, session, 401)
    await world.call("POST", "/auth/login", status=401, json=CREDENTIALS)
    await login(world, password="brand-new-password")


async def test_reset_link_expires_after_thirty_minutes(world: World) -> None:
    await register(world)
    await world.call("POST", "/auth/forgot-password", json={"email": "ravi@example.com"})
    async with world.resources.sessions() as db:
        rows = list(await db.scalars(select(EmailToken).where(EmailToken.purpose == "reset")))
        lifetime = rows[0].expires_at - datetime.now(UTC)
        assert timedelta(minutes=29) < lifetime <= timedelta(minutes=30)
        rows[0].expires_at = datetime.now(UTC)
        await db.commit()
    await world.call(
        "POST",
        "/auth/reset-password",
        status=422,
        json={
            "token": world.resources.email.last_token(),  # type: ignore[attr-defined]
            "password": "brand-new-password",
        },
    )


async def test_email_outage_does_not_fail_registration(world: World) -> None:
    world.resources.email.fail = True  # type: ignore[attr-defined]
    await register(world)


async def google_flow(world: World, status: int = 302) -> str:
    start = await world.call("GET", "/auth/google/login", status=302)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    response = await world.call(
        "GET", f"/auth/google/callback?code=abc&state={state}", status=status
    )
    return response.cookies.get("refresh_token", "")


async def test_google_creates_a_verified_account(world: World) -> None:
    token = await google_flow(world)
    await refresh_with(world, token, 200)
    async with world.resources.sessions() as db:
        user = await db.scalar(select(User).where(User.email == "gina@example.com"))
    assert user is not None and user.is_verified and user.password_hash is None
    assert (user.auth_provider, user.google_sub) == ("google", "google-sub-1")
    await google_flow(world)  # second sign-in finds the same account


async def test_google_links_verified_email_and_keeps_password(world: World) -> None:
    existing = await world.user("gina@example.com")
    await google_flow(world)
    user = await world.get_user(existing)
    assert user.google_sub == "google-sub-1" and user.password_hash
    await world.call(
        "POST", "/auth/login", status=200, json={"email": user.email, "password": PASSWORD}
    )


async def test_google_link_removes_password_set_by_unverified_registrant(world: World) -> None:
    existing = await world.user("gina@example.com", verified=False)
    await google_flow(world)
    user = await world.get_user(existing)
    assert user.is_verified and user.password_hash is None


async def test_google_rejects_bad_state_unverified_email_and_errors(world: World) -> None:
    await world.call("GET", "/auth/google/login", status=302)
    await world.call("GET", "/auth/google/callback?code=a&state=forged", status=401)
    world.client.cookies.clear()
    await world.call("GET", "/auth/google/callback?code=a&state=x", status=401)

    google = world.resources.google
    google.profile = GoogleProfile("s", "x@example.com", False, "X")  # type: ignore[attr-defined]
    await google_flow(world, 401)
    google.error = RuntimeError("token exchange failed")  # type: ignore[attr-defined]
    await google_flow(world, 401)


async def test_google_not_configured(world: World) -> None:
    world.resources.settings.google_client_id = ""
    await world.call("GET", "/auth/google/login", status=409)
