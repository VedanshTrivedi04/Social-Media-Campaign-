from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import AssetKind, AssetSource
from app.schemas.api.common import Request, Timestamped

UploadKind = Literal["logo", "product", "creative"]
UploadMime = Literal["image/png", "image/jpeg", "image/webp", "image/svg+xml", "application/pdf"]


class UploadUrlRequest(Request):
    kind: UploadKind
    mime: UploadMime
    size: int = Field(gt=0, le=10 * 1024 * 1024, description="Exact size in bytes")
    brand_id: uuid.UUID | None = None


class UploadUrlResponse(BaseModel):
    asset_id: uuid.UUID
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class AssetResponse(Timestamped):
    kind: AssetKind
    mime: str
    size_bytes: int
    source: AssetSource
    prompt: str | None
    brand_id: uuid.UUID | None
    post_id: uuid.UUID | None
    is_confirmed: bool
    url: str | None = Field(None, description="Temporary download URL")
