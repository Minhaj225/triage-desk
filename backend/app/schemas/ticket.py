from datetime import datetime
from typing import Any
from uuid import UUID

from ml.taxonomy import CATEGORIES
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.constants import (
    CategorySource,
    CustomerTier,
    Priority,
    TicketStatus,
)


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_id: str | None = Field(default=None, min_length=1, max_length=100)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    requester_email: EmailStr
    customer_tier: CustomerTier = "free"


class TicketAccepted(BaseModel):
    id: UUID
    status: TicketStatus


class IngestResult(BaseModel):
    ticket: TicketAccepted
    created: bool


class AssigneeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str


class TicketSummary(BaseModel):
    id: UUID
    subject: str
    status: TicketStatus
    category: str | None
    category_confidence: float | None
    category_source: CategorySource
    priority: Priority | None
    priority_reasons: list[str]
    assignee: AssigneeRead | None
    duplicate_of_id: UUID | None
    cluster_id: UUID | None
    created_at: datetime
    updated_at: datetime
    triaged_at: datetime | None
    due_at: datetime | None
    sla_breached_at: datetime | None


class TicketDetail(TicketSummary):
    source: str
    external_id: str | None
    body: str
    requester_email: str
    customer_tier: CustomerTier
    category_scores: dict[str, float] | None
    model_version: str | None
    attempts: int
    summary: str | None


class TicketPage(BaseModel):
    items: list[TicketSummary]
    next_cursor: str | None = Field(
        description="Opaque cursor for the next page; null on the last page"
    )


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TicketStatus | None = None
    assignee_id: UUID | None = None
    category: str | None = None
    priority: Priority | None = None

    @field_validator("category")
    @classmethod
    def _category_must_be_known(cls, value: str | None) -> str | None:
        if value is not None and value not in CATEGORIES:
            raise ValueError(f"must be one of {sorted(CATEGORIES)}")
        return value

    @model_validator(mode="after")
    def _reject_empty_or_null_updates(self) -> "TicketUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for field in ("status", "category", "priority"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class TicketEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    payload: dict[str, Any]
    actor: str
    created_at: datetime


class SimilarTicket(BaseModel):
    id: UUID
    subject: str
    status: TicketStatus
    category: str | None
    priority: Priority | None
    duplicate_of_id: UUID | None
    similarity: float
    created_at: datetime


class LatencySummary(BaseModel):
    p50_ms: float | None
    p95_ms: float | None


class HourlyCount(BaseModel):
    hour: datetime
    count: int


class MetricsSummary(BaseModel):
    total_tickets: int
    open_tickets: int = Field(
        description="Tickets still needing attention (not resolved/closed/failed)"
    )
    p1_open: int = Field(description="Open tickets at priority p1")
    by_status: dict[str, int]
    by_priority: dict[str, int]
    by_category: dict[str, int]
    triage_latency: LatencySummary
    duplicate_rate: float = Field(
        description="Duplicates divided by tickets that finished triage; 0 when none did"
    )
    queue_depth: int | None = Field(description="Messages waiting on the triage queue")
    sla_breaches: int
    tickets_per_hour: list[HourlyCount]
