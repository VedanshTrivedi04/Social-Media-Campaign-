"""PDF via WeasyPrint: cover, strategy, calendar table and one section per post."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.exports.data import ExportData

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(default=True, default_for_string=True),
)
_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}){1,2}$")
DEFAULT_ACCENT = "#0F766E"


def render_html(data: ExportData) -> str:
    accent = next((c for c in data.colors if _HEX.match(c)), DEFAULT_ACCENT)
    return _env.get_template("campaign.html.j2").render(data=data, accent=accent)


def _deny_fetch(url: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """The document is self-contained; fetching anything would be an SSRF or file read."""
    raise ValueError("External resources are disabled in exports")


def render_pdf(data: ExportData) -> bytes:
    # Imported lazily: WeasyPrint needs system libraries that only the container has.
    from weasyprint import HTML

    result: bytes = HTML(string=render_html(data), url_fetcher=_deny_fetch).write_pdf()
    return result
