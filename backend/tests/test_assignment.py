from collections.abc import Callable
from datetime import timedelta
from typing import Any

from app.services import assignment
from sqlalchemy.orm import Session


def test_least_loaded_skilled_agent_wins(
    db_session: Session, make_user: Callable[..., Any], make_ticket: Callable[..., Any]
) -> None:
    alpha = make_user(email="alpha@example.com", skills=["billing"])
    beta = make_user(email="beta@example.com", skills=["billing"])
    make_user(email="gamma@example.com", skills=["outage"])
    make_ticket(assignee_id=alpha.id, status="assigned")
    make_ticket(assignee_id=alpha.id, status="in_progress")

    assert assignment.choose_assignee(db_session, category="billing") == beta.id


def test_falls_back_to_any_active_agent_when_no_skill_matches(
    db_session: Session, make_user: Callable[..., Any], make_ticket: Callable[..., Any]
) -> None:
    alpha = make_user(email="alpha@example.com", skills=["billing"])
    gamma = make_user(email="gamma@example.com", skills=["outage"])
    make_ticket(assignee_id=alpha.id, status="assigned")

    assert assignment.choose_assignee(db_session, category="bug_report") == gamma.id


def test_tie_breaks_on_oldest_last_assignment(
    db_session: Session,
    make_user: Callable[..., Any],
    make_ticket: Callable[..., Any],
) -> None:
    alpha = make_user(email="alpha@example.com", skills=["billing"])
    beta = make_user(email="beta@example.com", skills=["billing"])
    now = make_ticket().created_at
    make_ticket(
        assignee_id=alpha.id,
        status="triaged",
        updated_at=now - timedelta(hours=2),
    )
    make_ticket(
        assignee_id=beta.id,
        status="triaged",
        updated_at=now - timedelta(hours=1),
    )

    assert assignment.choose_assignee(db_session, category="billing") == alpha.id


def test_duplicate_goes_to_the_originals_open_assignee(
    db_session: Session, make_user: Callable[..., Any], make_ticket: Callable[..., Any]
) -> None:
    alpha = make_user(email="alpha@example.com", skills=["billing"])
    make_user(email="beta@example.com", skills=["outage"])
    original = make_ticket(assignee_id=alpha.id, status="in_progress")

    chosen = assignment.choose_assignee(db_session, category="outage", duplicate_of_id=original.id)

    assert chosen == alpha.id


def test_closed_original_does_not_keep_the_assignee(
    db_session: Session, make_user: Callable[..., Any], make_ticket: Callable[..., Any]
) -> None:
    alpha = make_user(email="alpha@example.com", skills=["billing"])
    gamma = make_user(email="gamma@example.com", skills=["outage"])
    original = make_ticket(assignee_id=alpha.id, status="closed")

    chosen = assignment.choose_assignee(db_session, category="outage", duplicate_of_id=original.id)

    assert chosen == gamma.id


def test_inactive_agents_are_skipped(db_session: Session, make_user: Callable[..., Any]) -> None:
    make_user(email="inactive@example.com", skills=["billing"], is_active=False)
    beta = make_user(email="beta@example.com", skills=["billing"])

    assert assignment.choose_assignee(db_session, category="billing") == beta.id


def test_admin_only_pool_still_receives_tickets(
    db_session: Session, make_user: Callable[..., Any]
) -> None:
    admin = make_user(email="admin@example.com", role="admin")

    assert assignment.choose_assignee(db_session, category="billing") == admin.id


def test_agent_pool_is_preferred_over_admins(
    db_session: Session, make_user: Callable[..., Any]
) -> None:
    make_user(email="admin@example.com", role="admin")
    agent = make_user(email="agent@example.com", role="agent")

    assert assignment.choose_assignee(db_session, category="billing") == agent.id


def test_no_agents_means_no_assignee(db_session: Session) -> None:
    assert assignment.choose_assignee(db_session, category="billing") is None
