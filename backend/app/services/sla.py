"""SLA due-time calculation and the breach scan (Part 6.1/6.2)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Ticket, TicketEvent

SCAN_BATCH_SIZE = 200
CLOSED_STATUSES = ("resolved", "closed")


def due_at_for(priority: str, *, now: datetime | None = None) -> datetime:
    """SLA due time for a priority, anchored at triage time."""
    moment = now or datetime.now(UTC)
    return moment + timedelta(minutes=get_settings().sla_minutes(priority))


def scan_breaches(
    db: Session, *, now: datetime | None = None, limit: int = SCAN_BATCH_SIZE
) -> list[UUID]:
    """Flag open tickets past `due_at` once, returning the newly breached ids."""
    moment = now or datetime.now(UTC)
    candidates = db.execute(
        select(Ticket.id, Ticket.due_at)
        .where(
            Ticket.due_at.is_not(None),
            Ticket.due_at < moment,
            Ticket.sla_breached_at.is_(None),
            Ticket.status.not_in(CLOSED_STATUSES),
        )
        .order_by(Ticket.due_at)
        .limit(limit)
    ).all()

    breached: list[UUID] = []
    for ticket_id, due_at in candidates:
        result = db.execute(
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.sla_breached_at.is_(None),
                Ticket.status.not_in(CLOSED_STATUSES),
            )
            .values(sla_breached_at=moment, updated_at=moment)
            .returning(Ticket.id)
        )
        if result.first() is None:
            continue
        db.add(
            TicketEvent(
                ticket_id=ticket_id,
                type="sla_breached",
                payload={
                    "due_at": due_at.isoformat() if due_at else None,
                    "breached_at": moment.isoformat(),
                },
                actor="system",
            )
        )
        breached.append(ticket_id)

    if breached:
        db.commit()
    return breached
