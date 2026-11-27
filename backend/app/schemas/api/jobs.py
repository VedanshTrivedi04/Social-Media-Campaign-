from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.models.enums import JobStatus, JobType
from app.schemas.api.common import Timestamped


class JobResponse(Timestamped):
    type: JobType
    status: JobStatus
    progress: int
    current_step: str | None
    campaign_id: uuid.UUID | None
    post_id: uuid.UUID | None
    result: dict[str, Any] | None
    error: dict[str, Any] | None
    credits_cost: int
    credits_charged: bool
    started_at: datetime | None
    finished_at: datetime | None
    download_url: str | None = None
