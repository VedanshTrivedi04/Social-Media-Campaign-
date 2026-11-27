from __future__ import annotations

import uuid
from datetime import date, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, pg_enum
from app.models.enums import (
    CampaignStatus,
    FunnelStage,
    Objective,
    Platform,
    PostFormat,
    PostStatus,
    StrategyAuthor,
    VersionSource,
)


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("duration_days BETWEEN 1 AND 15", name="duration_range"),
        Index("ix_campaigns_user_created", "user_id", text("created_at DESC")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    brand_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL")
    )
    persona_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), default=list, server_default="{}", nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    objective: Mapped[Objective] = mapped_column(pg_enum(Objective, "objective"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    budget_inr: Mapped[int] = mapped_column(Integer, nullable=False)
    platforms: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    key_offer: Mapped[str | None] = mapped_column(String(500))
    extra_instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[CampaignStatus] = mapped_column(
        pg_enum(CampaignStatus, "campaign_status"), default=CampaignStatus.draft, nullable=False
    )


class CampaignStrategyVersion(Base):
    __tablename__ = "campaign_strategies"
    __table_args__ = (
        UniqueConstraint("campaign_id", "version", name="uq_campaign_strategies_version"),
        Index(
            "uq_campaign_strategies_current",
            "campaign_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[StrategyAuthor] = mapped_column(
        pg_enum(StrategyAuthor, "strategy_author"), nullable=False
    )


class CalendarPost(Base):
    __tablename__ = "calendar_posts"
    __table_args__ = (
        CheckConstraint("day_number BETWEEN 1 AND 15", name="day_range"),
        Index("ix_calendar_posts_campaign_day", "campaign_id", "day_number"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    post_date: Mapped[date] = mapped_column(Date, nullable=False)
    platform: Mapped[Platform] = mapped_column(pg_enum(Platform, "platform"), nullable=False)
    format: Mapped[PostFormat] = mapped_column(pg_enum(PostFormat, "post_format"), nullable=False)
    pillar: Mapped[str] = mapped_column(String(120), nullable=False)
    funnel_stage: Mapped[FunnelStage] = mapped_column(
        pg_enum(FunnelStage, "funnel_stage"), nullable=False
    )
    topic: Mapped[str] = mapped_column(String(300), nullable=False)
    hook: Mapped[str] = mapped_column(String(300), nullable=False)
    post_time: Mapped[time] = mapped_column(Time, nullable=False)
    status: Mapped[PostStatus] = mapped_column(
        pg_enum(PostStatus, "post_status"), default=PostStatus.draft, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    content: Mapped[PostContentRow | None] = relationship(lazy="raise", viewonly=True)
    variants: Mapped[list[PlatformVariantRow]] = relationship(
        lazy="raise", viewonly=True, order_by="PlatformVariantRow.platform"
    )


class PostContentRow(Base):
    __tablename__ = "post_contents"

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calendar_posts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    captions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    ctas: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
    creative_brief: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    script: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    quality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    score_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class PostContentVersion(Base):
    __tablename__ = "post_content_versions"
    __table_args__ = (
        UniqueConstraint("post_id", "version", name="uq_post_content_versions_version"),
    )

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calendar_posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source: Mapped[VersionSource] = mapped_column(
        pg_enum(VersionSource, "version_source"), nullable=False
    )


class PlatformVariantRow(Base):
    __tablename__ = "platform_variants"
    __table_args__ = (
        UniqueConstraint("post_id", "platform", name="uq_platform_variants_post_platform"),
    )

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calendar_posts.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[Platform] = mapped_column(pg_enum(Platform, "platform"), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    issues: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, nullable=False)
