from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from app.models import TicketEvent
from app.services import triage
from app.workers import tasks
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _event_count(db: Session, ticket_id: UUID, event_type: str) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(TicketEvent)
            .where(TicketEvent.ticket_id == ticket_id, TicketEvent.type == event_type)
        )
        or 0
    )


def test_claim_is_compare_and_set(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()

    assert triage.claim_ticket(db_session, ticket.id) is True
    assert triage.claim_ticket(db_session, ticket.id) is False

    db_session.refresh(ticket)
    assert ticket.status == "processing"
    assert ticket.attempts == 1
    assert _event_count(db_session, ticket.id, "processing") == 1


def test_finalise_requires_a_claim(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()
    assert triage.finalise_stub(db_session, ticket.id) is False
    db_session.refresh(ticket)
    assert ticket.status == "pending"


def test_finalise_marks_triaged_once(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()
    triage.claim_ticket(db_session, ticket.id)

    assert triage.finalise_stub(db_session, ticket.id) is True
    assert triage.finalise_stub(db_session, ticket.id) is False

    db_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert ticket.triaged_at is not None
    assert ticket.model_version == triage.STUB_MODEL_VERSION
    assert _event_count(db_session, ticket.id, "triaged") == 1


def test_find_stuck_tickets_uses_both_thresholds(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    now = datetime.now(UTC)
    old_pending = make_ticket(created_at=now - timedelta(minutes=10))
    fresh_pending = make_ticket()
    stale_processing = make_ticket(
        status="processing",
        created_at=now - timedelta(minutes=30),
        updated_at=now - timedelta(minutes=10),
    )
    recent_processing = make_ticket(status="processing")
    done = make_ticket(status="triaged", created_at=now - timedelta(days=1))

    found = triage.find_stuck_ticket_ids(db_session, now=now)

    assert set(found) == {old_pending.id, stale_processing.id}
    assert fresh_pending.id not in found
    assert recent_processing.id not in found
    assert done.id not in found


@pytest.fixture()
def task_session(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    @contextmanager
    def scope() -> Iterator[Session]:
        yield db_session

    monkeypatch.setattr(tasks, "session_scope", scope)
    yield db_session


def test_process_ticket_task_triages_once(
    task_session: Session, make_ticket: Callable[..., Any]
) -> None:
    ticket = make_ticket()

    assert tasks.process_ticket.run(str(ticket.id)) == "triaged"
    assert tasks.process_ticket.run(str(ticket.id)) == "skipped"

    task_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert _event_count(task_session, ticket.id, "triaged") == 1


def test_sweeper_requeues_stuck_tickets(
    task_session: Session,
    make_ticket: Callable[..., Any],
    enqueued: list[UUID],
) -> None:
    stuck = make_ticket(created_at=datetime.now(UTC) - timedelta(minutes=10))
    fresh = make_ticket()

    assert tasks.sweep_stuck_tickets.run() == 1
    assert enqueued == [stuck.id]
    assert fresh.id not in enqueued
