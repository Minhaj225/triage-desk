"""Ticket state transitions shared by the Celery tasks.

Kept separate from the Celery wrappers so tests can drive them with the
per-test database session.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import FailedJob, Ticket, TicketEvent

SWEEP_BATCH_SIZE = 100
MAX_STORED_ERROR_LENGTH = 2000
MAX_EVENT_ERROR_LENGTH = 500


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


def release_claim(db: Session, ticket_id: UUID) -> bool:
    """Put a claimed ticket back to `pending` so a retry can claim it again."""
    result = db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id, Ticket.status == "processing")
        .values(status="pending", updated_at=func.now())
        .returning(Ticket.id)
    )
    if result.first() is None:
        return False
    db.commit()
    return True


def finalise_ticket(
    db: Session,
    ticket_id: UUID,
    *,
    status: str,
    category: str,
    category_confidence: float,
    category_scores: dict[str, float],
    priority: str,
    priority_score: int,
    priority_reasons: list[str],
    embedding: list[float],
    assignee_id: UUID | None,
    duplicate_of_id: UUID | None,
    duplicate_similarity: float | None,
    cluster_id: UUID,
    due_at: datetime,
    model_version: str,
    now: datetime | None = None,
) -> bool:
    """Single compare-and-set update from `processing` plus the audit events."""
    moment = now or datetime.now(UTC)
    result = db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id, Ticket.status == "processing")
        .values(
            status=status,
            category=category,
            category_confidence=category_confidence,
            category_scores=category_scores,
            priority=priority,
            priority_reasons=priority_reasons,
            embedding=embedding,
            assignee_id=assignee_id,
            duplicate_of_id=duplicate_of_id,
            cluster_id=cluster_id,
            due_at=due_at,
            triaged_at=moment,
            model_version=model_version,
            updated_at=moment,
        )
        .returning(Ticket.id)
    )
    if result.first() is None:
        return False

    if duplicate_of_id is not None:
        db.add(
            TicketEvent(
                ticket_id=ticket_id,
                type="duplicate_detected",
                payload={
                    "duplicate_of_id": str(duplicate_of_id),
                    "similarity": duplicate_similarity,
                },
                actor="system",
            )
        )
    db.add(
        TicketEvent(
            ticket_id=ticket_id,
            type="triaged",
            payload={
                "category": category,
                "confidence": round(category_confidence, 4),
                "priority": priority,
                "score": priority_score,
                "model_version": model_version,
            },
            actor="system",
        )
    )
    if assignee_id is not None:
        db.add(
            TicketEvent(
                ticket_id=ticket_id,
                type="assigned",
                payload={"assignee_id": str(assignee_id), "strategy": "least_loaded_skill"},
                actor="system",
            )
        )
    db.commit()
    return True


def record_failure(
    db: Session,
    ticket_id: UUID,
    *,
    task: str,
    error: str,
    attempt: int | None = None,
) -> bool:
    """Final transition to `failed`, with a `failed_jobs` row and an event."""
    result = db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id, Ticket.status.in_(("pending", "processing")))
        .values(status="failed", updated_at=func.now())
        .returning(Ticket.attempts)
    )
    row = result.first()
    if row is None:
        return False

    resolved_attempt = attempt if attempt is not None else int(row[0])
    db.add(
        FailedJob(
            ticket_id=ticket_id,
            task=task,
            error=error[:MAX_STORED_ERROR_LENGTH],
            attempt=resolved_attempt,
        )
    )
    db.add(
        TicketEvent(
            ticket_id=ticket_id,
            type="failed",
            payload={
                "task": task,
                "error": error[:MAX_EVENT_ERROR_LENGTH],
                "attempt": resolved_attempt,
            },
            actor="system",
        )
    )
    db.commit()
    return True


def reclaim_stuck_tickets(db: Session, *, now: datetime | None = None) -> list[UUID]:
    """Return abandoned work to `pending` and list it for re-enqueueing.

    A worker killed after claiming a ticket leaves it `processing`; simply
    re-enqueueing it would fail the `pending -> processing` CAS forever. Reset
    stale claims in the same transaction that discovers them, then return both
    those ids and genuinely old pending tickets (bounded per sweep).
    """
    settings = get_settings()
    moment = now or datetime.now(UTC)
    pending_before = moment - timedelta(seconds=settings.sweeper_pending_after_seconds)
    processing_before = moment - timedelta(seconds=settings.sweeper_processing_after_seconds)

    stale_ids = (
        select(Ticket.id)
        .where(
            Ticket.status == "processing",
            Ticket.updated_at < processing_before,
        )
        .order_by(Ticket.updated_at)
        .limit(SWEEP_BATCH_SIZE)
        .scalar_subquery()
    )
    reclaimed = db.execute(
        update(Ticket)
        .where(Ticket.id.in_(stale_ids), Ticket.status == "processing")
        .values(status="pending", updated_at=moment)
        .returning(Ticket.id)
    ).all()
    pending = db.execute(
        select(Ticket.id)
        .where(
            Ticket.status == "pending",
            Ticket.created_at < pending_before,
        )
        .order_by(Ticket.created_at)
        .limit(SWEEP_BATCH_SIZE - len(reclaimed))
    ).all()
    db.commit()
    return [row[0] for row in reclaimed] + [row[0] for row in pending]
