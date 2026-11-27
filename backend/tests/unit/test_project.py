"""Repository-level guarantees: documented settings, no stubs or hard-coded models, and a
working eval harness."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.ai.fake import FakeAdapter
from app.ai.types import ProviderError
from app.core.config import ModelPrice, Settings
from evals import run as evals
from tests.conftest import make_settings

ROOT = Path(__file__).resolve().parents[2]
SOURCES = sorted(
    p for folder in ("app", "evals") for p in (ROOT / folder).rglob("*") if p.suffix in
    (".py", ".j2", ".yaml")
)  # fmt: skip


def test_env_example_documents_every_setting() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, re.MULTILINE))
    assert documented == {name.upper() for name in Settings.model_fields}
    assert ModelPrice().input == 0


def test_env_example_loads_as_valid_settings() -> None:
    settings = Settings(_env_file=ROOT / ".env.example")
    assert settings.llm_pricing["claude-opus-5-5"]["output"] == 20


def test_no_hard_coded_model_names_or_unfinished_code() -> None:
    models = re.compile(r"\b(claude-(opus|sonnet|haiku|fable)|gpt-\d|gemini-\d|text-embedding-)")
    unfinished = re.compile(r"\b(TODO|FIXME|XXX)\b|NotImplementedError|implement later")
    for path in SOURCES:
        text = path.read_text(encoding="utf-8")
        assert not models.search(text), f"hard-coded model name in {path}"
        assert not unfinished.search(text), f"unfinished code in {path}"


def test_no_queries_in_routers_or_framework_imports_in_services() -> None:
    for path in (ROOT / "app" / "api").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name != "health.py":  # readiness pings the database by design
            assert not re.search(r"\bfrom sqlalchemy import\b", text), path
    for path in (ROOT / "app" / "services").rglob("*.py"):
        assert not re.search(r"^from (fastapi|starlette)", path.read_text("utf-8"), re.M), path


def test_eval_brands_are_twenty_distinct_samples() -> None:
    brands = evals.load_brands()
    assert len({b["name"] for b in brands}) == 20
    assert len({b["objective"] for b in brands}) == 8
    for brand in brands:
        evals.context_for(brand)


async def test_eval_harness_passes_with_fixture_models() -> None:
    tally, text = await evals.run(make_settings(), brands=3, posts_per_brand=2)
    assert tally.passed, text
    assert tally.validity == 100 and tally.judge_average == 8
    assert "Result: PASS" in text and "Cost" in text


async def test_eval_harness_fails_on_invalid_output_or_low_judge_score() -> None:
    def broken_posts(request):  # type: ignore[no-untyped-def]
        return "{}" if request.step_name == "post" else None

    adapters = {name: FakeAdapter(broken_posts) for name in ("claude", "openai")}
    tally, text = await evals.run(make_settings(), brands=1, posts_per_brand=2, adapters=adapters)
    assert not tally.passed and tally.validity < 100 and "Result: FAIL" in text

    def harsh_judge(request):  # type: ignore[no-untyped-def]
        return '{"score": 4, "reasons": []}' if request.step_name == "judge" else None

    adapters = {name: FakeAdapter(harsh_judge) for name in ("claude", "openai")}
    tally, _ = await evals.run(make_settings(), brands=1, posts_per_brand=1, adapters=adapters)
    assert tally.validity == 100 and not tally.passed

    def down(_):  # type: ignore[no-untyped-def]
        return ProviderError("down", retryable=False)

    adapters = {name: FakeAdapter(down) for name in ("claude", "openai")}
    tally, _ = await evals.run(make_settings(), brands=1, posts_per_brand=1, adapters=adapters)
    assert tally.judge_average == 0


def test_eval_cli_exit_codes(monkeypatch: pytest.MonkeyPatch, capfd) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(evals, "get_settings", lambda: make_settings(llm_mode="live"))
    assert evals.main([]) == 2
    assert "Cannot run live evals" in capfd.readouterr().err
    assert evals.main(["--fake", "--brands", "1", "--posts-per-brand", "1"]) == 0
