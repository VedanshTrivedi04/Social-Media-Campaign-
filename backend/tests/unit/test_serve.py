"""The single-container supervisor used on hosts without background workers."""

from __future__ import annotations

import signal
import sys
import time
from collections.abc import Iterator

import pytest

from app.scripts import serve


@pytest.fixture(autouse=True)
def restore_signal_handlers() -> Iterator[None]:
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    yield
    for number, handler in saved.items():
        signal.signal(number, handler)


def forever() -> None:
    time.sleep(60)


def crash() -> None:
    raise RuntimeError("boom")


def finish() -> None:
    return None


@pytest.mark.skipif(sys.platform == "win32", reason="needs fork")
@pytest.mark.parametrize("failing", [crash, finish])
def test_any_child_exiting_stops_the_rest_and_fails(failing) -> None:  # type: ignore[no-untyped-def]
    started = time.monotonic()
    status = serve.supervise({"web": forever, "worker": failing})
    assert status != 0  # so the platform restarts the container
    assert time.monotonic() - started < 20


def test_worker_consumes_every_queue_with_beat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORKER_CONCURRENCY", "2")
    arguments = serve.worker_arguments()
    assert "-B" in arguments and "--concurrency=2" in arguments
    assert "--queues=generation,interactive,media,default" in arguments


def test_main_runs_only_the_web_server_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.delenv("RUN_WORKER_IN_WEB", raising=False)
    monkeypatch.setattr(serve, "run_web", lambda: calls.append("web"))
    monkeypatch.setattr(serve, "supervise", lambda targets: calls.append("supervise") or 1)
    assert serve.main() == 0
    monkeypatch.setenv("RUN_WORKER_IN_WEB", "true")
    assert serve.main() == 1
    assert calls == ["web", "supervise"]
