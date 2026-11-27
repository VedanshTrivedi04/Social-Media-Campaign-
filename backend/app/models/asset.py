from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, pg_enum
from app.models.enums import AssetKind, AssetSource


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (Index("ix_assets_user_created", "user_id", text("created_at DESC")),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    post_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("calendar_posts.id", ondelete="SET NULL")
    )
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id", ondelete="SET NULL"))
    kind: Mapped[AssetKind] = mapped_column(pg_enum(AssetKind, "asset_kind"), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    mime: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str | None] = mapped_column(Text)
    source: Mapped[AssetSource] = mapped_column(
        pg_enum(AssetSource, "asset_source"), nullable=False
    )
    # False until the uploaded object has been inspected by the confirm step.
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
