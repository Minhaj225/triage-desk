"""Ticket state transitions shared by the Celery tasks.

Kept separate from the Celery wrappers so tests can drive them with the
per-test database session.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Ticket, TicketEvent

STUB_MODEL_VERSION = "stub-v0"
SWEEP_BATCH_SIZE = 100


def claim_ticket(db: Session, ticket_id: UUID) -> bool:
    """Compare-and-set `pending -> processing`; False when already claimed."""
    result = db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id, Ticket.status == "pending")
        .values(status="processing", attempts=Ticket.attempts + 1, updated_at=func.now())
        .returning(Ticket.attempts)
    )
    row = result.first()
    if row is None:
        return False

    db.add(
        TicketEvent(
            ticket_id=ticket_id,
            type="processing",
            payload={"attempt": row[0]},
            actor="system",
        )
    )
    db.commit()
    return True


def finalise_stub(db: Session, ticket_id: UUID) -> bool:
    """Placeholder triage: `processing -> triaged` with no ML output yet."""
    result = db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id, Ticket.status == "processing")
        .values(
            status="triaged",
            triaged_at=func.now(),
            model_version=STUB_MODEL_VERSION,
            updated_at=func.now(),
        )
        .returning(Ticket.id)
    )
    if result.first() is None:
        return False

    db.add(
        TicketEvent(
            ticket_id=ticket_id,
            type="triaged",
            payload={"model_version": STUB_MODEL_VERSION, "stub": True},
            actor="system",
        )
    )
    db.commit()
    return True


def find_stuck_ticket_ids(db: Session, *, now: datetime | None = None) -> list[UUID]:
    """Pending tickets older than the intake grace period, plus stale claims."""
    settings = get_settings()
    moment = now or datetime.now(UTC)
    pending_before = moment - timedelta(seconds=settings.sweeper_pending_after_seconds)
    processing_before = moment - timedelta(seconds=settings.sweeper_processing_after_seconds)

    rows = db.execute(
        select(Ticket.id)
        .where(
            or_(
                (Ticket.status == "pending") & (Ticket.created_at < pending_before),
                (Ticket.status == "processing") & (Ticket.updated_at < processing_before),
            )
        )
        .order_by(Ticket.created_at)
        .limit(SWEEP_BATCH_SIZE)
    ).all()
    return [row[0] for row in rows]
