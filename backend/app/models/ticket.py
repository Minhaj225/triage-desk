from datetime import datetime
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin

EMBEDDING_DIMENSIONS = 384


class Ticket(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(
            "customer_tier IN ('free', 'pro', 'enterprise')", name="customer_tier_valid"
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'triaged', 'assigned', 'in_progress', "
            "'resolved', 'closed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint("category_source IN ('model', 'agent')", name="category_source_valid"),
        CheckConstraint(
            "priority IS NULL OR priority IN ('p1', 'p2', 'p3', 'p4')",
            name="priority_valid",
        ),
        UniqueConstraint("source", "external_id", name="uq_tickets_source_external_id"),
        Index(
            "uq_tickets_source_idempotency_key",
            "source",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_tickets_status_created", "status", "created_at"),
        Index("ix_tickets_priority_status", "priority", "status"),
        Index("ix_tickets_assignee_status", "assignee_id", "status"),
        Index("ix_tickets_cluster", "cluster_id"),
        Index(
            "ix_tickets_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    source: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    requester_email: Mapped[str] = mapped_column(Text, nullable=False)
    customer_tier: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'free'")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    category_scores: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    category_source: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'model'")
    )
    priority: Mapped[str | None] = mapped_column(String(2), nullable=True)
    priority_reasons: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb"), default=list
    )
    assignee_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    duplicate_of_id: Mapped[UUID | None] = mapped_column(ForeignKey("tickets.id"), nullable=True)
    cluster_id: Mapped[UUID | None] = mapped_column(nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIMENSIONS), nullable=True
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(100), nullable=True)
    api_key_id: Mapped[UUID | None] = mapped_column(ForeignKey("api_keys.id"), nullable=True)
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    triaged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_breached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
