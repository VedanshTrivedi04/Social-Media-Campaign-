from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, pg_enum
from app.models.enums import Objective


class Template(Base):
    __tablename__ = "templates"
    __table_args__ = (Index("ix_templates_user_created", "user_id", text("created_at DESC")),)

    # NULL means a global template visible to every user.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    objective: Mapped[Objective] = mapped_column(pg_enum(Objective, "objective"), nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
