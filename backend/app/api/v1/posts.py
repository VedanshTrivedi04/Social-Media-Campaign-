from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from app.api.v1.common import JOB, OWNED, PAGE_SIZE, Cursor, Limit, errors
from app.api.v1.presenters import job_accepted, page_of, post_response
from app.core.deps import DB, CurrentUser, Res, VerifiedUser, generate_rate_limit
from app.schemas.api.campaigns import (
    AiEditRequest,
    PostResponse,
    PostUpdate,
    RegeneratePostRequest,
    VariantsRequest,
    VersionResponse,
)
from app.schemas.api.common import JobAccepted, PageResponse
from app.services import posts as posts_service

router = APIRouter(prefix="/posts", tags=["posts"])
GENERATE = [Depends(generate_rate_limit)]


@router.get(
    "/{post_id}",
    summary="Get a post",
    description="One post with its content and platform variants.",
    response_model=PostResponse,
    responses=errors(*OWNED),
)
async def get_post(post_id: uuid.UUID, user: CurrentUser, db: DB) -> PostResponse:
    return post_response(await posts_service.get_post(db, user.id, post_id))


@router.patch(
    "/{post_id}",
    summary="Edit a post",
    description="Edit text, move to another day, or change status and time. Content edits "
    "create a new version.",
    response_model=PostResponse,
    responses=errors(*OWNED, "CONFLICT"),
)
async def update_post(
    post_id: uuid.UUID, body: PostUpdate, user: CurrentUser, db: DB
) -> PostResponse:
    changes = body.changes()
    if body.content is not None:
        # `script` may be set to null to remove it; other nulls mean "unchanged".
        content = body.content.model_dump(mode="json", exclude_unset=True)
        changes["content"] = {k: v for k, v in content.items() if v is not None or k == "script"}
    return post_response(await posts_service.update_post(db, user.id, post_id, changes))


@router.post(
    "/{post_id}/regenerate",
    status_code=202,
    summary="Regenerate one post",
    description="Rewrites all of the post, or a single field, without touching other posts.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=GENERATE,
)
async def regenerate(
    post_id: uuid.UUID,
    user: VerifiedUser,
    resources: Res,
    db: DB,
    body: RegeneratePostRequest | None = None,
) -> JobAccepted:
    request = body or RegeneratePostRequest()
    job = await posts_service.request_regeneration(
        resources, db, user.id, post_id, request.field, request.instructions
    )
    return job_accepted(job)


@router.post(
    "/{post_id}/ai-edit",
    status_code=202,
    summary="AI-edit part of a post",
    description="Shorter, funnier, more urgent, translated and so on, applied to one field or "
    "to one caption or CTA.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=GENERATE,
)
async def ai_edit(
    post_id: uuid.UUID, body: AiEditRequest, user: VerifiedUser, resources: Res, db: DB
) -> JobAccepted:
    job = await posts_service.request_ai_edit(
        resources, db, user.id, post_id, body.model_dump(mode="json")
    )
    return job_accepted(job)


@router.post(
    "/{post_id}/variants",
    status_code=202,
    summary="Create platform variants",
    description="Adapts the post for other platforms, replacing existing variants.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=GENERATE,
)
async def variants(
    post_id: uuid.UUID, body: VariantsRequest, user: VerifiedUser, resources: Res, db: DB
) -> JobAccepted:
    job = await posts_service.request_variants(resources, db, user.id, post_id, body.platforms)
    return job_accepted(job)


@router.post(
    "/{post_id}/image",
    status_code=202,
    summary="Generate a creative image",
    description="Feature-flagged. Returns CONFLICT when image generation is disabled.",
    response_model=JobAccepted,
    responses=errors(*JOB),
    dependencies=GENERATE,
)
async def image(post_id: uuid.UUID, user: VerifiedUser, resources: Res, db: DB) -> JobAccepted:
    return job_accepted(await posts_service.request_image(resources, db, user.id, post_id))


@router.get(
    "/{post_id}/versions",
    summary="List content versions",
    description="Newest first.",
    response_model=PageResponse[VersionResponse],
    responses=errors(*OWNED),
)
async def versions(
    post_id: uuid.UUID,
    user: CurrentUser,
    db: DB,
    cursor: Cursor = None,
    limit: Limit = PAGE_SIZE,
) -> PageResponse[VersionResponse]:
    page = await posts_service.list_versions(db, user.id, post_id, cursor=cursor, limit=limit)
    return page_of(page, VersionResponse)


@router.post(
    "/{post_id}/restore/{version}",
    summary="Restore a content version",
    description="Copies an old version into a new current version.",
    response_model=PostResponse,
    responses=errors(*OWNED),
)
async def restore(post_id: uuid.UUID, version: int, user: CurrentUser, db: DB) -> PostResponse:
    return post_response(await posts_service.restore_version(db, user.id, post_id, version))
