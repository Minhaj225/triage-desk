from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.config import get_settings
from app.models import TicketEvent
from app.services import sla
from sqlalchemy import func, select
from sqlalchemy.orm import Session

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize("priority", ["p1", "p2", "p3", "p4"])
def test_due_time_follows_the_configured_sla(priority: str) -> None:
    settings = get_settings()

    due = sla.due_at_for(priority, now=NOW)

    assert due == NOW + timedelta(minutes=settings.sla_minutes(priority))


def test_scan_flags_overdue_open_tickets_once(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    overdue = make_ticket(status="assigned", priority="p2", due_at=NOW - timedelta(minutes=1))
    fresh = make_ticket(status="assigned", due_at=NOW + timedelta(hours=1))
    resolved = make_ticket(status="resolved", due_at=NOW - timedelta(hours=1))
    closed = make_ticket(status="closed", due_at=NOW - timedelta(hours=1))
    no_due = make_ticket(status="triaged")
    already_flagged = make_ticket(status="assigned", due_at=NOW - timedelta(hours=2))
    already_flagged.sla_breached_at = NOW - timedelta(hours=1)
    db_session.flush()

    breached = sla.scan_breaches(db_session, now=NOW)

    assert breached == [overdue.id]
    db_session.refresh(overdue)
    assert overdue.sla_breached_at == NOW
    assert fresh.id not in breached
    assert resolved.id not in breached
    assert closed.id not in breached
    assert no_due.id not in breached
    assert already_flagged.id not in breached

    event_count = db_session.scalar(
        select(func.count())
        .select_from(TicketEvent)
        .where(TicketEvent.ticket_id == overdue.id, TicketEvent.type == "sla_breached")
    )
    assert event_count == 1

    assert sla.scan_breaches(db_session, now=NOW) == []


def test_scan_is_bounded(db_session: Session, make_ticket: Callable[..., Any]) -> None:
    for _ in range(3):
        make_ticket(status="assigned", due_at=NOW - timedelta(minutes=1))

    breached = sla.scan_breaches(db_session, now=NOW, limit=2)

    assert len(breached) == 2
