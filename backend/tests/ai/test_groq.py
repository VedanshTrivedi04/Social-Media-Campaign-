"""Groq adapter, retry-after handling, external database URLs and the test-database guard."""

from __future__ import annotations

from types import SimpleNamespace as NS
from typing import Any

import httpx
import openai
import pytest

from app.ai.adapters.groq import GroqAdapter
from app.ai.factory import build_llm_client
from app.ai.types import CompletionRequest, ProviderError
from app.core.config import normalise_database_url
from app.db.session import connect_args
from app.schemas.llm.post import PostContent
from tests.ai.test_client import ask, build, script
from tests.conftest import make_settings, require_disposable_database

HTTP = httpx.Request("POST", "https://api.test")


def request(max_tokens: int = 10000) -> CompletionRequest:
    return CompletionRequest("m", "sys", "usr", PostContent, "strong", 0.4, max_tokens, "p", {})


def sdk(outcome: Any, calls: list[dict[str, Any]]) -> Any:
    async def create(**kwargs: Any) -> Any:
        calls.append(kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return NS(chat=NS(completions=NS(create=create)))


def reply() -> Any:
    return NS(
        choices=[NS(finish_reason="stop", message=NS(content="{}"))],
        usage=NS(prompt_tokens=1, completion_tokens=1),
        model="m",
    )


async def test_json_schema_mode_caps_output_tokens() -> None:
    calls: list[dict[str, Any]] = []
    settings = make_settings(groq_max_output_tokens=4000)
    await GroqAdapter(settings, sdk(reply(), calls)).complete(request())
    sent = calls[0]
    assert sent["max_completion_tokens"] == 4000
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["temperature"] == 0.4 and "reasoning_effort" not in sent
    await GroqAdapter(settings, sdk(reply(), calls)).complete(request(300))
    assert calls[1]["max_completion_tokens"] == 300


async def test_json_object_mode_puts_the_schema_in_the_prompt() -> None:
    calls: list[dict[str, Any]] = []
    settings = make_settings(groq_structured_mode="json_object", groq_reasoning_effort="low")
    await GroqAdapter(settings, sdk(reply(), calls)).complete(request())
    sent = calls[0]
    assert sent["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in sent["messages"][0]["content"]
    assert '"captions"' in sent["messages"][0]["content"]
    assert sent["reasoning_effort"] == "low"


def status_error(status: int, headers: dict[str, str], body: object = None) -> Exception:
    response = httpx.Response(status, request=HTTP, headers=headers)
    return openai.APIStatusError("no", response=response, body=body)


@pytest.mark.parametrize(
    ("error", "retryable", "wait"),
    [
        (status_error(429, {"retry-after": "12"}), True, 12.0),
        (status_error(429, {"retry-after": "soon"}), True, None),
        (status_error(413, {}), False, None),
        (status_error(400, {}, {"code": "json_validate_failed"}), True, None),
    ],
)
async def test_error_translation(error: Exception, retryable: bool, wait: float | None) -> None:
    with pytest.raises(ProviderError) as caught:
        await GroqAdapter(make_settings(), sdk(error, [])).complete(request())
    assert (caught.value.retryable, caught.value.retry_after) == (retryable, wait)
    assert str(caught.value).startswith("groq")


async def test_no_embeddings_and_factory_builds_groq_only() -> None:
    with pytest.raises(ProviderError):
        await GroqAdapter(make_settings(), sdk(None, [])).embed("m", ["a"], 4)
    settings = make_settings(
        llm_mode="live", llm_primary="groq", llm_fallback="", groq_api_key="gsk_x"
    )
    assert settings.llm_fallback is None and settings.providers_in_use == ["groq"]
    client = build_llm_client(settings, lambda: None)  # type: ignore[arg-type,return-value]
    assert set(client.adapters) == {"groq"}
    await client.aclose()


@pytest.mark.parametrize(("asked", "waited"), [(20.0, 20.0), (500.0, 60.0)])
async def test_retry_waits_for_retry_after_up_to_the_cap(asked: float, waited: float) -> None:
    limited = ProviderError("429", retryable=True, retry_after=asked)
    client, _, _, sleeps = build(script(limited, '{"value": 1}'))
    await ask(client)
    assert sleeps == [waited]


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (
            "postgresql://postgres.abc:p%40ss@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            "postgresql+asyncpg://postgres.abc:p%40ss@aws-0-ap-south-1.pooler.supabase.com:5432"
            "/postgres?ssl=require",
        ),
        (
            "postgres://u:p@db.abc.supabase.co:5432/postgres?sslmode=verify-full",
            "postgresql+asyncpg://u:p@db.abc.supabase.co:5432/postgres?ssl=verify-full",
        ),
        (
            "postgresql+asyncpg://u:p@localhost:5433/db",
            "postgresql+asyncpg://u:p@localhost:5433/db",
        ),
        ("sqlite:///x", "sqlite:///x"),
        (
            "postgresql://postgres.abc:p@ss#w/rd?@aws-0.pooler.supabase.com:5432/postgres",
            "postgresql+asyncpg://postgres.abc:p%40ss%23w%2Frd%3F@aws-0.pooler.supabase.com:5432"
            "/postgres?ssl=require",
        ),
    ],
)
def test_database_url_normalisation(given: str, expected: str) -> None:
    assert normalise_database_url(given) == expected


def test_external_database_url_wins() -> None:
    settings = make_settings(external_database_url="postgresql://u:pw@db.x.supabase.co/postgres")
    assert settings.database_url == (
        "postgresql+asyncpg://u:pw@db.x.supabase.co/postgres?ssl=require"
    )
    assert "pw@db" not in repr(settings.external_database_url)


def test_transaction_pooler_disables_prepared_statements() -> None:
    assert connect_args("postgresql+asyncpg://u:p@h:5432/db") == {}
    args = connect_args("postgresql+asyncpg://u:p@h:6543/db")
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_name_func"]() != args["prepared_statement_name_func"]()


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://u:p@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
        "postgresql+asyncpg://u:p@db.example.com:5432/app_test",
        "postgresql+asyncpg://u:p@localhost:5433/planner",
    ],
)
def test_suite_refuses_to_erase_a_real_database(url: str) -> None:
    with pytest.raises(pytest.UsageError, match="Refusing"):
        require_disposable_database(url)
    require_disposable_database("postgresql+asyncpg://u:p@localhost:5433/planner_test")


async def test_row_level_security_is_on_for_every_table(sessions) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import text

    async with sessions() as db:
        unprotected = await db.execute(
            text(
                "SELECT relname FROM pg_class WHERE relkind = 'r' "
                "AND relnamespace = 'public'::regnamespace AND NOT relrowsecurity"
            )
        )
        assert unprotected.scalars().all() == []
