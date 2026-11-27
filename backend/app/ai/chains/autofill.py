"""Autofill: scrape a website and draft a Brand Kit. The result is a suggestion only."""

from __future__ import annotations

import re
import uuid
from typing import Any

from app.ai.client import LLMClient
from app.ai.rendering import render
from app.ai.scraper import SafeFetcher, extract_page
from app.schemas.llm.autofill import BrandAutofill

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}){1,2}$")


async def autofill_brand(
    url: str, fetcher: SafeFetcher, llm: LLMClient, *, job_id: uuid.UUID | None = None
) -> dict[str, Any]:
    page = extract_page(await fetcher.fetch(url))
    prompt = render(
        "autofill",
        url=url,
        title=page.title,
        description=page.description,
        theme_color=page.theme_color,
        headings=page.headings,
        text=page.text,
        meta={"url": url},
    )
    suggestion = await llm.structured(
        prompt,
        BrandAutofill,
        tier="fast",
        temperature=0.2,
        max_tokens=5000,
        step_name="autofill",
        job_id=job_id,
    )
    data = suggestion.model_dump(mode="json")
    data["colors"] = [c for c in data["colors"] if _HEX.match(c)][:8]
    data["website"] = page.url
    return data
