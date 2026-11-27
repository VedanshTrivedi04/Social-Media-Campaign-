"""SSRF-safe page fetcher and text extractor.

Every hop is resolved here, every resolved address must be public, and the connection is
pinned to a vetted address so a second DNS answer (rebinding) cannot redirect it.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT_SEC = 5.0
MAX_TOKENS = 8000
CHARS_PER_TOKEN = 4
ALLOWED_PORTS = {80, 443}
USER_AGENT = "CampaignPlannerBot/1.0"

Resolver = Callable[[str], Awaitable[list[str]]]


class ScrapeError(Exception):
    """The page could not be fetched."""


class UnsafeURLError(ScrapeError):
    """The URL points somewhere this server must not connect to."""


async def system_resolver(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def is_public_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour
        if ip.teredo:
            embedded = ip.teredo[1]
        if embedded is not None:
            return is_public_ip(str(embedded))
        # NAT64 can reach private IPv4 space through a translator.
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            return False
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def check_url_syntax(url: str) -> tuple[str, str, int]:
    """Validate scheme, host, port and credentials. Returns `(scheme, host, port)`."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise UnsafeURLError("The URL is malformed") from exc
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError("Only http and https URLs are allowed")
    if not parts.hostname:
        raise UnsafeURLError("The URL has no host")
    if parts.username or parts.password:
        raise UnsafeURLError("URLs with credentials are not allowed")
    port = port or (443 if parts.scheme == "https" else 80)
    if port not in ALLOWED_PORTS:
        raise UnsafeURLError("Only ports 80 and 443 are allowed")
    return parts.scheme, parts.hostname, port


@dataclass
class FetchedPage:
    url: str
    html: str


@dataclass
class ScrapedPage:
    url: str
    title: str = ""
    description: str = ""
    theme_color: str = ""
    headings: list[str] = field(default_factory=list)
    text: str = ""


class SafeFetcher:
    def __init__(
        self,
        resolver: Resolver = system_resolver,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        timeout: float = TIMEOUT_SEC,
        max_bytes: int = MAX_BYTES,
        max_redirects: int = MAX_REDIRECTS,
    ) -> None:
        self.resolver = resolver
        self.transport = transport
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects

    async def _vetted_address(self, host: str) -> str:
        try:
            ipaddress.ip_address(host)
            addresses = [host]
        except ValueError:
            try:
                addresses = await self.resolver(host)
            except OSError as exc:
                raise ScrapeError("The host name could not be resolved") from exc
        if not addresses:
            raise ScrapeError("The host name could not be resolved")
        if not all(is_public_ip(a) for a in addresses):
            raise UnsafeURLError("The URL resolves to a non-public network address")
        return addresses[0]

    async def fetch(self, url: str) -> FetchedPage:
        try:
            async with asyncio.timeout(self.timeout):
                return await self._fetch(url)
        except TimeoutError as exc:
            raise ScrapeError("The website took too long to respond") from exc
        except httpx.HTTPError as exc:
            raise ScrapeError("The website could not be fetched") from exc

    async def _fetch(self, url: str) -> FetchedPage:
        current = url
        async with httpx.AsyncClient(
            transport=self.transport,
            follow_redirects=False,
            trust_env=False,  # an environment proxy would bypass address vetting
            timeout=self.timeout,
        ) as client:
            for _ in range(self.max_redirects + 1):
                _, host, _ = check_url_syntax(current)
                address = await self._vetted_address(host)
                original = httpx.URL(current)
                request = client.build_request(
                    "GET",
                    original.copy_with(host=address),
                    headers={
                        "Host": original.netloc.decode("ascii"),
                        "User-Agent": USER_AGENT,
                        "Accept": "text/html,application/xhtml+xml,text/plain",
                    },
                    extensions={"sni_hostname": original.raw_host.decode("ascii")},
                )
                response = await client.send(request, stream=True)
                try:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise ScrapeError("The website sent an invalid redirect")
                        current = urljoin(current, location)
                        continue
                    if response.status_code >= 400:
                        raise ScrapeError(f"The website returned HTTP {response.status_code}")
                    content_type = response.headers.get("content-type", "text/html").lower()
                    if "html" not in content_type and "text/plain" not in content_type:
                        raise ScrapeError("The URL is not a web page")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > self.max_bytes:
                            raise ScrapeError("The page is larger than 2 MB")
                    try:
                        text = body.decode(response.charset_encoding or "utf-8", errors="replace")
                    except LookupError:
                        text = body.decode("utf-8", errors="replace")
                    return FetchedPage(current, text)
                finally:
                    await response.aclose()
        raise ScrapeError("Too many redirects")


def extract_page(page: FetchedPage, max_tokens: int = MAX_TOKENS) -> ScrapedPage:
    soup = BeautifulSoup(page.html, "html.parser")

    def meta(**attrs: Any) -> str:
        tag = soup.find("meta", attrs=attrs)
        return str(tag.get("content", "")).strip()[:500] if tag else ""

    result = ScrapedPage(url=page.url)
    result.title = soup.title.get_text(" ", strip=True)[:300] if soup.title else ""
    result.description = meta(name="description") or meta(property="og:description")
    result.theme_color = meta(name="theme-color")
    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe", "head"]):
        tag.decompose()
    result.headings = [
        text[:200]
        for h in soup.find_all(["h1", "h2", "h3"])[:40]
        if (text := h.get_text(" ", strip=True))
    ]
    main = soup.find("main") or soup.find("article") or soup.body or soup
    lines = (line.strip() for line in main.get_text("\n").splitlines())
    text = "\n".join(line for line in lines if line)
    result.text = text[: max_tokens * CHARS_PER_TOKEN]
    return result
