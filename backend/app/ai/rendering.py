"""Renders `<name>_vN.j2` templates with `system` and `user` blocks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.ai.types import RenderedPrompt

PROMPT_DIR = Path(__file__).parent / "prompts"
_FENCE_TAG = re.compile(r"<\s*/?\s*source_content\b[^>]*>", re.IGNORECASE)


def fence(value: object) -> str:
    """Wrap untrusted text, removing any tag that could close the fence early."""
    text = str(value)
    while _FENCE_TAG.search(text):
        text = _FENCE_TAG.sub("", text)
    return f"<source_content>\n{text.strip()}\n</source_content>"


# Autoescape is off on purpose: output is plain text for a model, not HTML.
_env = Environment(
    loader=FileSystemLoader(PROMPT_DIR),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    autoescape=False,  # noqa: S701
)
_env.filters["fence"] = fence


def render(
    name: str, *, version: int = 1, meta: dict[str, Any] | None = None, **variables: Any
) -> RenderedPrompt:
    template_name = f"{name}_v{version}"
    template = _env.get_template(f"{template_name}.j2")

    def block(block_name: str) -> str:
        context = template.new_context(dict(variables))
        return "".join(template.blocks[block_name](context)).strip()

    return RenderedPrompt(
        name=name,
        version=template_name,
        system=block("system"),
        user=block("user"),
        meta=meta or {},
    )
