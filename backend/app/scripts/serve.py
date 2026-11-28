"""Serve the API, optionally with the Celery worker and beat in the same container.

For plans without background workers (`RUN_WORKER_IN_WEB=true`). The application is
imported once and the web server and worker are forked from it, so they share that
memory instead of each loading its own copy. If either one exits, the other is stopped
and this process exits, so the platform restarts the container rather than leaving jobs
queued with nobody to run them.
"""

from __future__ import annotations

import contextlib
import gc
import os
import signal
import sys
import time
from collections.abc import Callable

import structlog
import uvicorn

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.main import create_app

SHUTDOWN_GRACE_SEC = 25.0
log = structlog.get_logger(__name__)


def run_web() -> None:
    # Proxy headers are trusted only from the addresses in FORWARDED_ALLOW_IPS.
    uvicorn.run(
        create_app,
        factory=True,
        host="0.0.0.0",  # noqa: S104 - the container must accept the platform's traffic
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
        access_log=False,
    )


def worker_arguments() -> list[str]:
    return [
        "worker",
        "-B",  # embedded beat: run only ONE instance of this service
        "--schedule=/tmp/celerybeat-schedule",
        "--queues=generation,interactive,media,default",
        f"--concurrency={os.environ.get('WORKER_CONCURRENCY', '1')}",
        f"--max-tasks-per-child={os.environ.get('WORKER_MAX_TASKS_PER_CHILD', '50')}",
        "--without-gossip",
        "--without-mingle",
        f"--loglevel={get_settings().log_level}",
    ]


def run_worker() -> None:
    from app.workers.celery_app import celery_app

    celery_app.worker_main(worker_arguments())


def supervise(targets: dict[str, Callable[[], None]]) -> int:
    """Fork one child per target and return a non-zero status once any of them exits."""
    if sys.platform == "win32":  # pragma: no cover - containers are Linux
        raise SystemExit("RUN_WORKER_IN_WEB needs Linux; run the worker separately")

    # Keep the garbage collector from touching (and so copying) the shared pages.
    gc.freeze()
    children: dict[int, str] = {}
    for name, target in targets.items():
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                target()
                code = 0
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
            except BaseException as exc:
                log.error("child_crashed", child=name, exc_info=exc)
            finally:
                os._exit(code)
        children[pid] = name

    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True
        for pid in list(children):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    pid, status = os.wait()
    name = children.pop(pid, "unknown")
    exit_code = os.waitstatus_to_exitcode(status)
    requested = stopping
    log.warning("child_exited", child=name, exit_code=exit_code, shutdown_requested=requested)
    stop()
    deadline = time.monotonic() + SHUTDOWN_GRACE_SEC
    while children and time.monotonic() < deadline:
        done, _ = os.waitpid(-1, os.WNOHANG)
        if done:
            children.pop(done, None)
        else:
            time.sleep(0.2)
    for pid in children:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    # An unrequested exit is a failure even if the child reported success.
    return 0 if requested else (exit_code or 1)


def main() -> int:
    configure_logging(get_settings().log_level)
    if os.environ.get("RUN_WORKER_IN_WEB", "false").lower() != "true":
        run_web()
        return 0
    # Import the worker's modules before forking so that they are shared too.
    import app.workers.tasks  # noqa: F401

    return supervise({"web": run_web, "worker": run_worker})


if __name__ == "__main__":
    raise SystemExit(main())
