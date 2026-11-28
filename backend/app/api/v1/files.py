from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from app.api.v1.common import errors
from app.core.deps import Res
from app.schemas.api.common import MessageResponse
from app.services import files as files_service

router = APIRouter(prefix="/files", tags=["files"])
Token = Annotated[str, Query(max_length=2000, description="From an upload or download URL")]


@router.put(
    "",
    summary="Upload a file",
    description="Target of the upload URL when files are stored in the database. The signed "
    "token fixes the key, type and size, and expires after 15 minutes.",
    response_model=MessageResponse,
    responses=errors("UNAUTHORIZED", "NOT_FOUND", "VALIDATION_ERROR"),
)
async def upload(request: Request, resources: Res, token: Token) -> MessageResponse:
    await files_service.receive_upload(
        resources, token, request.headers.get("content-type", ""), request.stream()
    )
    return MessageResponse(message="Uploaded")


@router.get(
    "",
    summary="Download a file",
    description="Target of a download URL when files are stored in the database.",
    response_class=Response,
    response_model=None,
    responses={
        **errors("UNAUTHORIZED", "NOT_FOUND", "VALIDATION_ERROR"),
        200: {"content": {"application/octet-stream": {}}, "description": "The file"},
    },
)
async def download(resources: Res, token: Token) -> Response:
    file = await files_service.open_download(resources, token)
    headers = {
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, no-store",
    }
    if file.filename:
        headers["Content-Disposition"] = f'attachment; filename="{file.filename}"'
    return Response(file.content, media_type=file.content_type, headers=headers)
