"""Campaign exports. A PDF that takes too long to render becomes a background job."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.container import Resources
from app.core.errors import Conflict
from app.exports.csv_export import render_csv
from app.exports.data import ExportData, ExportPost, safe_filename
from app.exports.ics_export import render_ics
from app.exports.pdf_export import render_pdf
from app.exports.xlsx_export import render_xlsx
from app.models import Asset, CalendarPost, GenerationJob
from app.models.enums import AssetKind, AssetSource, JobType
from app.repositories import brands as brands_repo
from app.repositories import users as users_repo
from app.schemas.llm.strategy import CampaignStrategy
from app.services import jobs
from app.services.assets import final_key
from app.services.campaigns import calendar_view

FORMATS: dict[str, tuple[Callable[[ExportData], bytes], str]] = {
    "csv": (render_csv, "text/csv; charset=utf-8"),
    "xlsx": (render_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "pdf": (render_pdf, "application/pdf"),
    "ics": (render_ics, "text/calendar; charset=utf-8"),
}


@dataclass(frozen=True)
class ExportFile:
    content: bytes
    filename: str
    media_type: str


def _export_post(post: CalendarPost) -> ExportPost:
    content = post.content
    extra: dict[str, Any] = {}
    if content:
        extra = {
            "captions": content.captions,
            "ctas": content.ctas,
            "hashtags": list(content.hashtags),
            "creative_brief": content.creative_brief,
            "script": content.script,
            "score": float(content.quality_score) if content.quality_score is not None else None,
        }
    return ExportPost(
        post_id=post.id,
        day=post.day_number,
        date=post.post_date,
        time=post.post_time,
        platform=post.platform.value,
        format=post.format.value,
        pillar=post.pillar,
        stage=post.funnel_stage.value,
        topic=post.topic,
        hook=post.hook,
        status=post.status.value,
        **extra,
    )


async def load_data(db: AsyncSession, user_id: uuid.UUID, campaign_id: uuid.UUID) -> ExportData:
    view = await calendar_view(db, user_id, campaign_id)
    if not view.posts:
        raise Conflict("Generate the campaign before exporting it")
    brand = await brands_repo.get_brand(db, user_id, view.campaign.brand_id)
    campaign = view.campaign
    return ExportData(
        campaign_name=campaign.name,
        brand_name=brand.name if brand else "",
        objective=campaign.objective.value,
        start_date=campaign.start_date,
        end_date=campaign.start_date + timedelta(days=campaign.duration_days - 1),
        budget_inr=campaign.budget_inr,
        platforms=list(campaign.platforms),
        colors=list(brand.colors) if brand else [],
        strategy=CampaignStrategy.model_validate(view.strategy.data) if view.strategy else None,
        posts=[_export_post(p) for p in view.posts],
    )


async def _render(data: ExportData, export_format: str) -> ExportFile:
    renderer, media_type = FORMATS[export_format]
    content = await asyncio.to_thread(renderer, data)
    return ExportFile(content, safe_filename(data.campaign_name, export_format), media_type)


async def export_campaign(
    resources: Resources,
    db: AsyncSession,
    user_id: uuid.UUID,
    campaign_id: uuid.UUID,
    export_format: str,
    ip: str,
) -> ExportFile | GenerationJob:
    data = await load_data(db, user_id, campaign_id)
    users_repo.add_audit(
        db, user_id, "export", "campaign", campaign_id, {"format": export_format}, ip
    )
    await db.commit()
    if export_format != "pdf":
        return await _render(data, export_format)
    try:
        return await asyncio.wait_for(
            _render(data, "pdf"), timeout=resources.settings.pdf_sync_timeout_sec
        )
    except TimeoutError:
        return await jobs.create_job(
            resources,
            db,
            user_id,
            JobType.export,
            campaign_id=campaign_id,
            params={"format": "pdf"},
        )


async def render_to_asset(
    resources: Resources, user_id: uuid.UUID, campaign_id: uuid.UUID, export_format: str
) -> dict[str, Any]:
    async with resources.sessions() as db:
        data = await load_data(db, user_id, campaign_id)
    file = await _render(data, export_format)
    asset_id = uuid.uuid4()
    media_type = file.media_type.split(";")[0]
    key = final_key(user_id, asset_id, media_type)
    await resources.storage.put(key, file.content, media_type)
    async with resources.sessions() as db:
        db.add(
            Asset(
                id=asset_id,
                user_id=user_id,
                kind=AssetKind.export,
                storage_key=key,
                mime=media_type,
                size_bytes=len(file.content),
                source=AssetSource.ai,
                is_confirmed=True,
            )
        )
        await db.commit()
    return {"asset_id": str(asset_id), "filename": file.filename}
