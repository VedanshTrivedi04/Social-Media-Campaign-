"""ORM row -> response DTO conversions that need more than attribute copying."""

from __future__ import annotations

from app.core.container import Resources
from app.models import Asset, CalendarPost, GenerationJob
from app.repositories.pagination import Page
from app.schemas.api.assets import AssetResponse
from app.schemas.api.campaigns import ContentResponse, PostResponse, VariantResponse
from app.schemas.api.common import JobAccepted, PageResponse
from app.services import assets as assets_service


def job_accepted(job: GenerationJob) -> JobAccepted:
    return JobAccepted(job_id=job.id, status="queued", credits_reserved=job.credits_cost)


def page_of[M, S](page: Page[M], schema: type[S]) -> PageResponse[S]:
    items = [schema.model_validate(item) for item in page.items]  # type: ignore[attr-defined]
    return PageResponse[S](items=items, next_cursor=page.next_cursor)


def post_response(post: CalendarPost) -> PostResponse:
    return PostResponse(
        id=post.id,
        created_at=post.created_at,
        updated_at=post.updated_at,
        campaign_id=post.campaign_id,
        day_number=post.day_number,
        post_date=post.post_date,
        platform=post.platform,
        format=post.format,
        pillar=post.pillar,
        funnel_stage=post.funnel_stage,
        topic=post.topic,
        hook=post.hook,
        post_time=post.post_time,
        status=post.status,
        position=post.position,
        content=ContentResponse.model_validate(post.content) if post.content else None,
        variants=[VariantResponse.model_validate(v) for v in post.variants],
    )


def asset_response(resources: Resources, asset: Asset) -> AssetResponse:
    response = AssetResponse.model_validate(asset)
    response.url = assets_service.download_url(resources, asset)
    return response
