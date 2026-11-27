"""Single-step jobs: strategy, post, AI edit, variants, image, autofill, voice, export."""

from __future__ import annotations

import uuid
from typing import Any

from app.ai import rag
from app.ai.chains.ai_edit import ai_edit
from app.ai.chains.autofill import autofill_brand
from app.ai.chains.post import FIELD_SCHEMAS, generate_post, regenerate_field
from app.ai.chains.strategy import generate_strategy
from app.models import Asset, CalendarPost
from app.models.enums import (
    AssetKind,
    AssetSource,
    DocumentSource,
    Platform,
    StrategyAuthor,
    VersionSource,
)
from app.repositories import campaigns as campaigns_repo
from app.schemas.llm.post import PostContent
from app.services import content as content_service
from app.services import exports as exports_service
from app.services.assets import final_key
from app.services.generation import common
from app.services.generation.runtime import JobContext, JobFailed
from app.services.strategy import add_version


async def _load_post(job: JobContext) -> tuple[CalendarPost, common.Loaded]:
    if job.post_id is None:
        raise JobFailed("The post no longer exists")
    async with job.sessions() as db:
        post = await campaigns_repo.get_post_full(db, job.user_id, job.post_id)
    if post is None:
        raise JobFailed("The post no longer exists")
    return post, await common.load_campaign(job, post.campaign_id)


def _require_content(post: CalendarPost) -> PostContent:
    if post.content is None:
        raise JobFailed("This post has no content yet")
    return content_service.to_model(post.content)


async def _save(
    job: JobContext,
    post_id: uuid.UUID,
    content: PostContent,
    fields: tuple[str, ...],
    source: VersionSource,
    issues: list[str],
) -> int:
    dumped = content.model_dump(mode="json")
    await job.checkpoint()
    async with job.sessions() as db:
        row = await content_service.save_content(
            db,
            job.user_id,
            post_id,
            {name: dumped[name] for name in fields},
            source,
            breakdown={"issues": issues},
        )
        await db.commit()
        return row.version


async def strategy(job: JobContext) -> dict[str, Any]:
    if job.campaign_id is None:
        raise JobFailed("The campaign no longer exists")
    loaded = await common.load_campaign(job, job.campaign_id)
    await job.progress("strategy", 0, 1)
    result = await generate_strategy(
        loaded.ctx,
        job.llm,
        instructions=job.params.get("instructions"),
        current=loaded.strategy,
        job_id=job.id,
    )
    await job.checkpoint()
    async with job.sessions() as db:
        row = await add_version(
            db, job.user_id, job.campaign_id, result.model_dump(mode="json"), StrategyAuthor.ai
        )
        await db.commit()
    await job.partial("strategy", row.id)
    return {"campaign_id": str(job.campaign_id), "version": row.version}


async def post(job: JobContext) -> dict[str, Any]:
    current_post, loaded = await _load_post(job)
    field = job.params.get("field") or "all"
    instructions = job.params.get("instructions")
    slot = common.slot_from_post(current_post, loaded.ctx)
    existing = content_service.to_model(current_post.content) if current_post.content else None
    await job.progress("content", 0, 2)
    fields: tuple[str, ...]
    if field == "all":
        content, report = await generate_post(
            loaded.ctx,
            loaded.strategy,
            slot,
            job.llm,
            instructions=instructions,
            current=existing,
            job_id=job.id,
        )
        fields = content_service.CONTENT_FIELDS
    else:
        content, report = await regenerate_field(
            loaded.ctx,
            loaded.strategy,
            slot,
            job.llm,
            _require_content(current_post),
            field,
            instructions=instructions,
            job_id=job.id,
        )
        fields = (FIELD_SCHEMAS[field][1],)
    version = await _save(job, current_post.id, content, fields, VersionSource.ai, report.issues)
    await job.partial("post", current_post.id)
    await job.progress("score", 1, 2)
    if field == "all" and current_post.variants:
        # The old adaptations describe the old copy, so rewrite the ones that exist.
        await common.adapt_and_store(
            job, loaded.ctx, current_post, content, [v.platform for v in current_post.variants]
        )
    await common.score_and_store(job, loaded.ctx, current_post.id)
    return {"post_id": str(current_post.id), "version": version, "field": field}


async def edit(job: JobContext) -> dict[str, Any]:
    current_post, loaded = await _load_post(job)
    params = job.params
    await job.progress("edit", 0, 2)
    content, report = await ai_edit(
        loaded.ctx,
        job.llm,
        _require_content(current_post),
        current_post.platform,
        field=params["field"],
        action=params["action"],
        index=params.get("index"),
        target_language=params.get("target_language"),
        custom_instruction=params.get("custom_instruction"),
        job_id=job.id,
    )
    version = await _save(
        job,
        current_post.id,
        content,
        (FIELD_SCHEMAS[params["field"]][1],),
        VersionSource.ai_edit,
        report.issues,
    )
    await job.partial("post", current_post.id)
    await job.progress("score", 1, 2)
    await common.score_and_store(job, loaded.ctx, current_post.id)
    return {"post_id": str(current_post.id), "version": version, "field": params["field"]}


async def variants(job: JobContext) -> dict[str, Any]:
    current_post, loaded = await _load_post(job)
    content = _require_content(current_post)
    platforms = [Platform(p) for p in job.params["platforms"]]
    for index, platform in enumerate(platforms):
        await job.progress("variants", index, len(platforms))
        await common.adapt_and_store(job, loaded.ctx, current_post, content, [platform])
    await job.partial("post", current_post.id)
    return {"post_id": str(current_post.id), "platforms": job.params["platforms"]}


async def image(job: JobContext) -> dict[str, Any]:
    current_post, loaded = await _load_post(job)
    brief = _require_content(current_post).creative_brief
    prompt = (
        f"Social media creative for {loaded.ctx.brand.name}. Concept: {brief.concept}. "
        f"Layout: {brief.layout}. Colours: {', '.join(brief.colors)}. "
        f"Text on image: {brief.text_on_image}. No logos of other companies, no real people's "
        "likenesses."
    )[:3000]
    await job.progress("image", 0, 1)
    generated = await job.resources.images.generate(prompt)
    await job.checkpoint()
    asset_id = uuid.uuid4()
    key = final_key(job.user_id, asset_id, generated.mime)
    await job.resources.storage.put(key, generated.data, generated.mime)
    async with job.sessions() as db:
        db.add(
            Asset(
                id=asset_id,
                user_id=job.user_id,
                post_id=current_post.id,
                brand_id=loaded.campaign.brand_id,
                kind=AssetKind.creative,
                storage_key=key,
                mime=generated.mime,
                size_bytes=len(generated.data),
                prompt=prompt,
                source=AssetSource.ai,
                is_confirmed=True,
            )
        )
        await db.commit()
    await job.partial("asset", asset_id)
    return {"post_id": str(current_post.id), "asset_id": str(asset_id)}


async def autofill(job: JobContext) -> dict[str, Any]:
    await job.progress("fetch", 0, 1)
    suggestion = await autofill_brand(
        job.params["url"], job.resources.fetcher, job.llm, job_id=job.id
    )
    # A suggestion only: nothing is saved until the user creates the brand.
    return {"brand": suggestion}


async def voice_ingest(job: JobContext) -> dict[str, Any]:
    brand_id = uuid.UUID(job.params["brand_id"])
    await job.progress("embed", 0, 1)
    count = await rag.embed_and_store(
        job.sessions,
        job.llm,
        job.user_id,
        brand_id,
        job.params["texts"],
        DocumentSource.past_post,
        job.id,
    )
    if not count:
        raise JobFailed("There was no text to store, or the brand no longer exists")
    return {"brand_id": str(brand_id), "chunks": count}


async def export(job: JobContext) -> dict[str, Any]:
    if job.campaign_id is None:
        raise JobFailed("The campaign no longer exists")
    await job.progress("render", 0, 1)
    return await exports_service.render_to_asset(
        job.resources, job.user_id, job.campaign_id, job.params["format"]
    )
