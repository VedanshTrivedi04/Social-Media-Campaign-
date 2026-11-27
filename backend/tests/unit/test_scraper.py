"""SSRF protection: private targets, redirects, rebinding, size, time and content."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.ai.scraper import (
    FetchedPage,
    SafeFetcher,
    ScrapeError,
    UnsafeURLError,
    extract_page,
    is_public_ip,
    system_resolver,
)
from tests.fakes import SAMPLE_HTML

PUBLIC = "93.184.216.34"


def resolver_for(table: dict[str, list[str]]):  # type: ignore[no-untyped-def]
    async def resolve(host: str) -> list[str]:
        return table.get(host, [PUBLIC])

    return resolve


def fetcher(handler=None, table=None, **kwargs) -> tuple[SafeFetcher, list[httpx.Request]]:  # type: ignore[no-untyped-def]
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request) if handler else httpx.Response(200, html=SAMPLE_HTML)

    transport = httpx.MockTransport(record)
    return SafeFetcher(resolver_for(table or {}), transport, **kwargs), seen


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://127.1.2.3/",
        "http://10.0.0.5/",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.64.0.1/",
        "http://0.0.0.0/",
        "http://224.0.0.1/",
        "http://240.0.0.1/",
        "http://[::1]/",
        "http://[fd00::1]/",
        "http://[fe80::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[::ffff:169.254.169.254]/",
        "http://[64:ff9b::a00:1]/",
    ],
)
async def test_private_ip_literals_are_blocked_without_a_request(url: str) -> None:
    safe, seen = fetcher()
    with pytest.raises(UnsafeURLError):
        await safe.fetch(url)
    assert seen == []


@pytest.mark.parametrize(
    "addresses",
    [["127.0.0.1"], ["10.1.2.3"], ["169.254.169.254"], [PUBLIC, "192.168.0.9"], ["::1"]],
)
async def test_hostnames_resolving_to_private_addresses_are_blocked(addresses: list[str]) -> None:
    safe, seen = fetcher(table={"internal.example": addresses})
    with pytest.raises(UnsafeURLError):
        await safe.fetch("http://internal.example/")
    assert seen == []


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/",
        "gopher://example.com/",
        "http:///nohost",
        "http://user:pass@example.com/",
        "http://example.com:6379/",
        "http://example.com:99999/",
    ],
)
async def test_bad_urls_are_rejected(url: str) -> None:
    safe, seen = fetcher()
    with pytest.raises(UnsafeURLError):
        await safe.fetch(url)
    assert seen == []


@pytest.mark.parametrize(
    "target",
    [
        "http://127.0.0.1/admin",
        "http://169.254.169.254/",
        "http://evil-internal.example/",
        "file:///etc/passwd",
    ],
)
async def test_redirect_to_private_target_is_blocked(target: str) -> None:
    safe, seen = fetcher(
        lambda r: httpx.Response(302, headers={"location": target}),
        table={"evil-internal.example": ["10.0.0.1"]},
    )
    with pytest.raises(UnsafeURLError):
        await safe.fetch("https://public.example/start")
    assert len(seen) == 1  # only the first, public, hop was requested


async def test_connection_is_pinned_to_the_vetted_address() -> None:
    """A second DNS answer cannot redirect the connection (DNS rebinding)."""
    safe, seen = fetcher()
    page = await safe.fetch("https://shop.example/path?q=1")
    request = seen[0]
    assert request.url.host == PUBLIC
    assert request.headers["host"] == "shop.example"
    assert request.extensions["sni_hostname"] == "shop.example"
    assert page.url == "https://shop.example/path?q=1"


async def test_follows_at_most_three_redirects() -> None:
    def chain(hops: int):  # type: ignore[no-untyped-def]
        def handler(request: httpx.Request) -> httpx.Response:
            number = int(request.url.path.strip("/") or 0)
            if number < hops:
                return httpx.Response(302, headers={"location": f"/{number + 1}"})
            return httpx.Response(200, html="<title>done</title>")

        return handler

    allowed, _ = fetcher(chain(3))
    assert (await allowed.fetch("http://a.example/0")).url.endswith("/3")
    refused, _ = fetcher(chain(4))
    with pytest.raises(ScrapeError, match="Too many redirects"):
        await refused.fetch("http://a.example/0")


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(200, html="x" * (2 * 1024 * 1024 + 1)), "larger than 2 MB"),
        (
            httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}),
            "not a web page",
        ),
        (httpx.Response(404), "HTTP 404"),
        (httpx.Response(302), "invalid redirect"),
    ],
)
async def test_response_limits(response: httpx.Response, message: str) -> None:
    safe, _ = fetcher(lambda _: response)
    with pytest.raises(ScrapeError, match=message):
        await safe.fetch("http://a.example/")


async def test_overall_timeout() -> None:
    async def slow(host: str) -> list[str]:
        await asyncio.sleep(1)
        return [PUBLIC]

    with pytest.raises(ScrapeError, match="too long"):
        await SafeFetcher(slow, timeout=0.05).fetch("http://a.example/")


async def test_resolution_and_transport_errors() -> None:
    async def failing(host: str) -> list[str]:
        raise OSError("nxdomain")

    async def empty(host: str) -> list[str]:
        return []

    for resolve in (failing, empty):
        with pytest.raises(ScrapeError, match="could not be resolved"):
            await SafeFetcher(resolve).fetch("http://a.example/")

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    safe, _ = fetcher(boom)
    with pytest.raises(ScrapeError, match="could not be fetched"):
        await safe.fetch("http://a.example/")


async def test_system_resolver_blocks_localhost() -> None:
    assert "127.0.0.1" in await system_resolver("localhost")
    with pytest.raises(UnsafeURLError):
        await SafeFetcher().fetch("http://localhost/")


def test_ip_classification() -> None:
    assert is_public_ip(PUBLIC) and is_public_ip("2606:4700:4700::1111")
    assert not is_public_ip("not-an-ip")


def test_extraction_strips_scripts_and_truncates() -> None:
    page = extract_page(FetchedPage("https://chai.example", SAMPLE_HTML))
    assert page.title == "Chai Point - Fresh tea"
    assert page.description == "Fresh chai delivered across Bengaluru"
    assert page.theme_color == "#0F766E"
    assert page.headings == ["Chai made fresh"]
    assert "steal()" not in page.text and ".x{}" not in page.text
    long = extract_page(FetchedPage("u", f"<body>{'word ' * 20000}</body>"))
    assert len(long.text) == 8000 * 4
