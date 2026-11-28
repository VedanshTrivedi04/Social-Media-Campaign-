"""Receive and serve files behind the signed links used by database storage."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.core.container import Resources
from app.core.errors import NotFound, ValidationFailed
from app.integrations import file_links
from app.repositories import files as files_repo

INLINE_TYPES = ("image/png", "image/jpeg", "image/webp")


@dataclass(frozen=True)
class Download:
    content: bytes
    content_type: str
    filename: str | None  # set when the file must be saved rather than displayed


def _require_database_storage(resources: Resources) -> None:
    if resources.settings.storage_backend != "database":
        raise NotFound("file")


async def receive_upload(
    resources: Resources, token: str, content_type: str, body: AsyncIterator[bytes]
) -> None:
    _require_database_storage(resources)
    claims = file_links.read_token(resources.settings, token, "put")
    if content_type.split(";")[0].strip() != claims["type"]:
        raise ValidationFailed("Content-Type does not match the upload request")
    expected = int(claims["size"])
    data = bytearray()
    async for chunk in body:
        data.extend(chunk)
        if len(data) > expected:
            raise ValidationFailed("The file is larger than the upload request allowed")
    if len(data) != expected:
        raise ValidationFailed("The uploaded file size does not match the request")
    async with resources.sessions() as db:
        # A link stops working once its asset is confirmed or deleted.
        if not await files_repo.awaiting_upload(db, claims["key"]):
            raise NotFound("file")
    await resources.storage.put(claims["key"], bytes(data), claims["type"])


async def open_download(resources: Resources, token: str) -> Download:
    _require_database_storage(resources)
    claims = file_links.read_token(resources.settings, token, "get")
    async with resources.sessions() as db:
        found = await files_repo.load(db, claims["key"])
    if found is None:
        raise NotFound("file")
    content, content_type = found
    filename = claims.get("name")
    # Anything other than a plain raster image is downloaded, never rendered here.
    if filename is None and content_type not in INLINE_TYPES:
        filename = str(claims["key"]).rsplit("/", 1)[-1]
    if filename is not None:
        filename = re.sub(r"[^A-Za-z0-9._-]+", "-", str(filename))[:100] or "download"
    return Download(content, content_type, filename)
