from __future__ import annotations

import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, pg_enum
from app.models.enums import DocumentSource, Language

EMBEDDING_DIM = 1536


def _text_array() -> Mapped[list[str]]:
    return mapped_column(ARRAY(Text), default=list, server_default="{}", nullable=False)


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (Index("ix_brands_user_created", "user_id", text("created_at DESC")),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    website: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    mission: Mapped[str] = mapped_column(Text, default="", nullable=False)
    usp: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tone: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    colors: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    logo_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id", ondelete="SET NULL", use_alter=True)
    )
    do_words: Mapped[list[str]] = _text_array()
    dont_words: Mapped[list[str]] = _text_array()
    language_default: Mapped[Language] = mapped_column(
        pg_enum(Language, "language"), default=Language.english, nullable=False
    )


class Persona(Base):
    __tablename__ = "personas"

    brand_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    age_min: Mapped[int | None] = mapped_column(Integer)
    age_max: Mapped[int | None] = mapped_column(Integer)
    gender: Mapped[str | None] = mapped_column(String(40))
    locations: Mapped[list[str]] = _text_array()
    income_band: Mapped[str | None] = mapped_column(String(80))
    interests: Mapped[list[str]] = _text_array()
    pain_points: Mapped[list[str]] = _text_array()


class Product(Base):
    __tablename__ = "products"

    brand_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    price_inr: Mapped[int | None] = mapped_column(Integer)
    features: Mapped[list[str]] = _text_array()
    benefits: Mapped[list[str]] = _text_array()
    offer: Mapped[str | None] = mapped_column(String(500))
    image_asset_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), default=list, server_default="{}", nullable=False
    )
    landing_url: Mapped[str | None] = mapped_column(String(500))


class Competitor(Base):
    __tablename__ = "competitors"

    brand_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class BrandDocument(Base):
    __tablename__ = "brand_documents"
    __table_args__ = (
        Index(
            "ix_brand_documents_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    brand_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[DocumentSource] = mapped_column(
        pg_enum(DocumentSource, "document_source"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
