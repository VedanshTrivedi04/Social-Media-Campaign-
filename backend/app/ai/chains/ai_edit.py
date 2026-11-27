"""AI edit: apply one editing action to one field (or one item of a list field)."""

from __future__ import annotations

import json
import uuid
from typing import Literal

from app.ai.chains.post import FIELD_SCHEMAS, brand_rules
from app.ai.client import LLMClient
from app.ai.rendering import render
from app.ai.validators import LIMIT_TEXT, Report, validate_post_content
from app.models.enums import Language, Platform
from app.schemas.llm.context import CampaignContext
from app.schemas.llm.post import EditedText, PostContent

EditAction = Literal[
    "shorter",
    "longer",
    "funnier",
    "formal",
    "urgent",
    "emoji_more",
    "emoji_less",
    "translate",
]
EditField = Literal["captions", "ctas", "hashtags", "brief", "script"]

ACTION_TEXT: dict[str, str] = {
    "shorter": "make it noticeably shorter",
    "longer": "make it longer with more useful detail",
    "funnier": "make it funnier while staying on brand",
    "formal": "make it more formal and professional",
    "urgent": "add honest urgency without inventing deadlines or scarcity",
    "emoji_more": "add a few more relevant emoji",
    "emoji_less": "remove most emoji",
    "translate": "translate it",
}
INDEXED_FIELDS = ("captions", "ctas")


async def ai_edit(
    ctx: CampaignContext,
    llm: LLMClient,
    content: PostContent,
    platform: Platform,
    *,
    field: str,
    action: str,
    index: int | None = None,
    target_language: str | None = None,
    custom_instruction: str | None = None,
    job_id: uuid.UUID | None = None,
) -> tuple[PostContent, Report]:
    if action == "translate" and target_language:
        ctx = ctx.model_copy(update={"languages": [Language(target_language)]})
    schema, attribute = FIELD_SCHEMAS[field]
    value = getattr(content, attribute)
    if value is None:
        raise ValueError(f"This post has no {field} to edit")
    single = index is not None and field in INDEXED_FIELDS
    if single:
        assert index is not None  # noqa: S101
        source = value[index].text
    else:
        source = json.dumps(content.model_dump(mode="json")[attribute], ensure_ascii=False)
    prompt = render(
        "ai_edit",
        ctx=ctx,
        action=action,
        action_description=ACTION_TEXT[action],
        target_language=target_language or "",
        field=field,
        content=source,
        limits=LIMIT_TEXT[platform],
        custom_instruction=custom_instruction or "",
        meta={
            "original": source,
            "action": action,
            "target_language": target_language,
            "format": "reel",
        },
    )
    result = await llm.structured(
        prompt,
        EditedText if single else schema,
        tier="fast",
        temperature=0.6,
        max_tokens=6000,
        step_name="ai_edit",
        job_id=job_id,
    )
    if single:
        assert isinstance(result, EditedText) and index is not None  # noqa: S101
        items = list(value)
        items[index] = items[index].model_copy(update={"text": result.text})
        new_value: object = items
    else:
        new_value = getattr(result, attribute)
    updated = content.model_copy(update={attribute: new_value})
    return updated, validate_post_content(updated, platform, brand_rules(ctx))
