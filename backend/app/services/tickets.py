from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.logging import get_logger
from app.models import Ticket, TicketEvent
from app.schemas.ticket import TicketCreate

logger = get_logger("services.tickets")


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
