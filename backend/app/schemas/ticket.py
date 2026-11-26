from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.constants import CustomerTier, TicketStatus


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
