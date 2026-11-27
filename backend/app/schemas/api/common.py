from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ShortStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Item = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
HttpUrlStr = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^https?://\S+$")
]


class Request(BaseModel):
    """Unknown fields are rejected, so a stray `user_id` in a body is an error."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PatchRequest(Request):
    """PATCH bodies: omitted means unchanged; explicit null is only for `nullable` fields."""

    def changes(self, nullable: frozenset[str] = frozenset()) -> dict[str, Any]:
        data = self.model_dump(exclude_unset=True)
        return {k: v for k, v in data.items() if v is not None or k in nullable}


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Timestamped(Response):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class PageResponse[T](BaseModel):
    items: list[T]
    next_cursor: str | None = Field(None, description="Pass as ?cursor= for the next page")


class MessageResponse(BaseModel):
    message: str


class JobAccepted(BaseModel):
    job_id: uuid.UUID
    status: str = "queued"
    credits_reserved: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
