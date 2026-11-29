"""Domain vocabulary shared by models, schemas and (later) the triage pipeline."""

from typing import Literal, get_args

Role = Literal["agent", "admin"]
ROLES: tuple[str, ...] = get_args(Role)

CustomerTier = Literal["free", "pro", "enterprise"]
CUSTOMER_TIERS: tuple[str, ...] = get_args(CustomerTier)

TicketStatus = Literal[
    "pending",
    "processing",
    "triaged",
    "assigned",
    "in_progress",
    "resolved",
    "closed",
    "failed",
]
TICKET_STATUSES: tuple[str, ...] = get_args(TicketStatus)

# Work that still needs an agent's attention; resolved, closed and failed do not.
OPEN_STATUSES: tuple[str, ...] = ("pending", "processing", "triaged", "assigned", "in_progress")

Priority = Literal["p1", "p2", "p3", "p4"]
PRIORITIES: tuple[str, ...] = get_args(Priority)

CategorySource = Literal["model", "agent"]
CATEGORY_SOURCES: tuple[str, ...] = get_args(CategorySource)
