from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import ApiError
from app.logging import get_logger
from app.models import Ticket, TicketEvent, User
from app.schemas.ticket import TicketCreate, TicketUpdate

logger = get_logger("services.tickets")

# Part 5.2 status graph. Targets that only the pipeline or the retry endpoint
# may set are excluded from agent PATCH requests below.
STATUS_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"processing", "closed"},
    "processing": {"triaged", "assigned", "failed"},
    "triaged": {"assigned", "in_progress", "closed"},
    "assigned": {"triaged", "in_progress", "closed"},
    "in_progress": {"resolved", "assigned", "closed"},
    "resolved": {"in_progress", "closed"},
    "closed": set(),
    "failed": {"pending"},
}
SYSTEM_ONLY_TARGETS = {"pending", "processing", "failed"}
CLOSED_STATUSES = {"resolved", "closed"}


@dataclass(frozen=True)
class IngestOutcome:
    ticket: Ticket
    created: bool


def _find_existing(
    db: Session,
    *,
    source: str,
    external_id: str | None,
    idempotency_key: str | None,
) -> Ticket | None:
    if external_id is not None:
        existing = db.scalar(
            select(Ticket).where(Ticket.source == source, Ticket.external_id == external_id)
        )
        if existing is not None:
            return existing
    if idempotency_key is not None:
        return db.scalar(
            select(Ticket).where(
                Ticket.source == source,
                Ticket.idempotency_key == idempotency_key,
            )
        )
    return None


def ingest_ticket(
    db: Session,
    payload: TicketCreate,
    *,
    source: str,
    api_key_id: UUID | None = None,
    idempotency_key: str | None = None,
    actor: str = "system",
) -> IngestOutcome:
    """Insert a ticket and its `created` event in one transaction.

    Repeats identified by `(source, external_id)` or `(source, idempotency_key)`
    return the original ticket with `created=False`.
    """
    existing = _find_existing(
        db,
        source=source,
        external_id=payload.external_id,
        idempotency_key=idempotency_key,
    )
    if existing is not None:
        return IngestOutcome(ticket=existing, created=False)

    ticket = Ticket(
        source=source,
        external_id=payload.external_id,
        idempotency_key=idempotency_key,
        subject=payload.subject,
        body=payload.body,
        requester_email=str(payload.requester_email),
        customer_tier=payload.customer_tier,
        status="pending",
        api_key_id=api_key_id,
    )
    db.add(ticket)
    try:
        db.flush()
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                type="created",
                payload={"source": source},
                actor=actor,
            )
        )
        db.commit()
    except IntegrityError:
        # Concurrent repeat: the unique constraint won, return the winner.
        db.rollback()
        existing = _find_existing(
            db,
            source=source,
            external_id=payload.external_id,
            idempotency_key=idempotency_key,
        )
        if existing is None:
            raise
        return IngestOutcome(ticket=existing, created=False)

    db.refresh(ticket)
    logger.info(
        "ticket_ingested",
        ticket_id=str(ticket.id),
        source=source,
        customer_tier=ticket.customer_tier,
    )
    return IngestOutcome(ticket=ticket, created=True)


def apply_ticket_update(
    db: Session,
    ticket: Ticket,
    payload: TicketUpdate,
    *,
    actor: str,
) -> Ticket:
    """Apply validated status/category/priority/assignee changes in one commit."""
    now = datetime.now(UTC)
    settings = get_settings()

    if payload.status is not None and payload.status != ticket.status:
        if ticket.status == "failed":
            raise ApiError(
                409,
                "invalid_transition",
                "Use the retry endpoint to requeue a failed ticket",
            )
        if (
            payload.status not in STATUS_TRANSITIONS.get(ticket.status, set())
            or payload.status in SYSTEM_ONLY_TARGETS
        ):
            raise ApiError(
                409,
                "invalid_transition",
                f"Cannot move a ticket from {ticket.status} to {payload.status}",
                details=[{"from": ticket.status, "to": payload.status}],
            )
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                type="status_changed",
                payload={"from": ticket.status, "to": payload.status},
                actor=actor,
            )
        )
        ticket.status = payload.status

    if payload.category is not None and payload.category != ticket.category:
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                type="category_overridden",
                payload={
                    "from": ticket.category,
                    "to": payload.category,
                    "confidence": ticket.category_confidence,
                },
                actor=actor,
            )
        )
        ticket.category = payload.category
        ticket.category_source = "agent"

    if payload.priority is not None and payload.priority != ticket.priority:
        db.add(
            TicketEvent(
                ticket_id=ticket.id,
                type="priority_overridden",
                payload={
                    "from": ticket.priority,
                    "to": payload.priority,
                    "confidence": ticket.category_confidence,
                },
                actor=actor,
            )
        )
        ticket.priority = payload.priority
        if ticket.status not in CLOSED_STATUSES:
            anchor = ticket.triaged_at or now
            ticket.due_at = anchor + timedelta(minutes=settings.sla_minutes(payload.priority))
            if ticket.sla_breached_at is not None and ticket.due_at > now:
                ticket.sla_breached_at = None

    if "assignee_id" in payload.model_fields_set:
        new_assignee_id = payload.assignee_id
        if new_assignee_id is not None:
            assignee = db.get(User, new_assignee_id)
            if assignee is None or not assignee.is_active:
                raise ApiError(
                    422,
                    "invalid_assignee",
                    "Assignee must be an active user",
                    details=[{"assignee_id": str(new_assignee_id)}],
                )
        if new_assignee_id != ticket.assignee_id:
            db.add(
                TicketEvent(
                    ticket_id=ticket.id,
                    type="reassigned",
                    payload={
                        "from": str(ticket.assignee_id) if ticket.assignee_id else None,
                        "to": str(new_assignee_id) if new_assignee_id else None,
                    },
                    actor=actor,
                )
            )
            ticket.assignee_id = new_assignee_id

    db.commit()
    db.refresh(ticket)
    return ticket


def retry_failed_ticket(db: Session, ticket_id: UUID, *, actor: str) -> Ticket:
    """Reset a failed ticket to pending with a fresh retry budget."""
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ApiError(404, "not_found", "Ticket not found")
    if ticket.status != "failed":
        raise ApiError(409, "not_retryable", "Only failed tickets can be retried")

    ticket.status = "pending"
    ticket.attempts = 0
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            type="retried",
            payload={"manual": True},
            actor=actor,
        )
    )
    db.commit()
    db.refresh(ticket)
    logger.info("ticket_retry_requested", ticket_id=str(ticket.id), actor=actor)
    return ticket
