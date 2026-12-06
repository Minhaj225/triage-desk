from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from app.models import FailedJob, TicketEvent
from app.models.ticket import EMBEDDING_DIMENSIONS
from app.services import triage
from sqlalchemy import func, select
from sqlalchemy.orm import Session

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


def vector(*values: float) -> list[float]:
    return [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]


def event_count(db: Session, ticket_id: UUID, event_type: str) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(TicketEvent)
            .where(TicketEvent.ticket_id == ticket_id, TicketEvent.type == event_type)
        )
        or 0
    )


def finalise(db: Session, ticket_id: UUID, **overrides: Any) -> bool:
    values: dict[str, Any] = {
        "status": "triaged",
        "category": "billing",
        "category_confidence": 0.8,
        "category_scores": {"billing": 0.8},
        "priority": "p3",
        "priority_score": 2,
        "priority_reasons": ["Category billing (+1)"],
        "embedding": vector(1.0),
        "assignee_id": None,
        "duplicate_of_id": None,
        "duplicate_similarity": None,
        "cluster_id": ticket_id,
        "due_at": NOW + timedelta(hours=24),
        "model_version": "test-v1",
        "now": NOW,
    }
    values.update(overrides)
    return triage.finalise_ticket(db, ticket_id, **values)


def test_claim_is_compare_and_set(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()

    assert triage.claim_ticket(db_session, ticket.id) is True
    assert triage.claim_ticket(db_session, ticket.id) is False

    db_session.refresh(ticket)
    assert ticket.status == "processing"
    assert ticket.attempts == 1
    assert event_count(db_session, ticket.id, "processing") == 1


def test_release_claim_returns_the_ticket_to_pending(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    ticket = make_ticket()
    triage.claim_ticket(db_session, ticket.id)

    assert triage.release_claim(db_session, ticket.id) is True
    assert triage.release_claim(db_session, ticket.id) is False

    db_session.refresh(ticket)
    assert ticket.status == "pending"
    assert ticket.attempts == 1


def test_finalise_requires_a_claim(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()

    assert finalise(db_session, ticket.id) is False
    db_session.refresh(ticket)
    assert ticket.status == "pending"


def test_finalise_marks_triaged_once(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()
    triage.claim_ticket(db_session, ticket.id)

    assert finalise(db_session, ticket.id) is True
    assert finalise(db_session, ticket.id) is False

    db_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert ticket.triaged_at == NOW
    assert ticket.embedding == vector(1.0)
    assert ticket.model_version == "test-v1"
    assert event_count(db_session, ticket.id, "triaged") == 1


def test_finalise_records_assignment_and_duplicate_events(
    db_session: Session,
    make_user: Callable[..., Any],
    make_ticket: Callable[..., Any],
) -> None:
    agent = make_user()
    original = make_ticket(status="triaged")
    ticket = make_ticket()
    triage.claim_ticket(db_session, ticket.id)

    finalise(
        db_session,
        ticket.id,
        status="assigned",
        assignee_id=agent.id,
        duplicate_of_id=original.id,
        duplicate_similarity=0.93,
        cluster_id=original.id,
    )

    types = db_session.scalars(
        select(TicketEvent.type).where(TicketEvent.ticket_id == ticket.id).order_by(TicketEvent.id)
    ).all()
    assert types == ["processing", "duplicate_detected", "triaged", "assigned"]


def test_record_failure_inserts_failed_job_and_event(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    ticket = make_ticket()
    triage.claim_ticket(db_session, ticket.id)

    assert triage.record_failure(
        db_session,
        ticket.id,
        task="app.workers.tasks.process_ticket",
        error="ClassifierError: artifact unavailable",
    )
    assert not triage.record_failure(
        db_session,
        ticket.id,
        task="app.workers.tasks.process_ticket",
        error="second delivery",
    )

    db_session.refresh(ticket)
    assert ticket.status == "failed"
    job = db_session.scalar(select(FailedJob).where(FailedJob.ticket_id == ticket.id))
    assert job is not None
    assert job.attempt == 1
    assert "artifact unavailable" in job.error
    assert event_count(db_session, ticket.id, "failed") == 1


def test_reclaim_stuck_tickets_resets_stale_claims_and_uses_both_thresholds(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    old_pending = make_ticket(created_at=NOW - timedelta(minutes=10))
    fresh_pending = make_ticket(created_at=NOW)
    stale_processing = make_ticket(
        status="processing",
        created_at=NOW - timedelta(minutes=30),
        updated_at=NOW - timedelta(minutes=10),
    )
    recent_processing = make_ticket(status="processing", created_at=NOW, updated_at=NOW)
    done = make_ticket(status="triaged", created_at=NOW - timedelta(days=1))

    found = triage.reclaim_stuck_tickets(db_session, now=NOW)

    assert set(found) == {old_pending.id, stale_processing.id}
    assert fresh_pending.id not in found
    assert recent_processing.id not in found
    assert done.id not in found

    db_session.refresh(stale_processing)
    assert stale_processing.status == "pending"
    assert stale_processing.updated_at == NOW
