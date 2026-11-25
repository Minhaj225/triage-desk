import pytest
from app.models import Ticket, User
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def make_ticket(db_session: Session, **overrides: object) -> Ticket:
    values: dict[str, object] = {
        "source": "api",
        "subject": "Charged twice",
        "body": "I was charged twice for the same invoice.",
        "requester_email": "jane@example.com",
    }
    values.update(overrides)
    ticket = Ticket(**values)  # type: ignore[arg-type]
    db_session.add(ticket)
    db_session.flush()
    return ticket


def test_role_check_constraint(db_session: Session) -> None:
    db_session.add(
        User(
            email="owner@example.com",
            password_hash="x",
            display_name="Owner",
            role="owner",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_external_id_is_unique_per_source(db_session: Session) -> None:
    make_ticket(db_session, external_id="ZD-1")

    with pytest.raises(IntegrityError):
        make_ticket(db_session, external_id="ZD-1")
    db_session.rollback()


def test_same_external_id_in_another_source_is_allowed(db_session: Session) -> None:
    make_ticket(db_session, source="api", external_id="ZD-1")
    make_ticket(db_session, source="webhook:generic", external_id="ZD-1")

    db_session.flush()
    assert db_session.query(Ticket).count() == 2


def test_ticket_defaults_and_embedding_round_trip(db_session: Session) -> None:
    ticket = make_ticket(db_session, embedding=[0.25] * 384)
    db_session.refresh(ticket)

    assert ticket.status == "pending"
    assert ticket.customer_tier == "free"
    assert ticket.category_source == "model"
    assert ticket.attempts == 0
    assert ticket.priority_reasons == []
    assert ticket.id is not None
    assert ticket.created_at is not None

    vector_literal = "[" + ",".join(["0.25"] * 384) + "]"
    similarity = db_session.execute(
        text(
            "SELECT 1 - (embedding <=> CAST(:vector AS vector)) FROM tickets WHERE id = :ticket_id"
        ),
        {"vector": vector_literal, "ticket_id": ticket.id},
    ).scalar_one()
    assert similarity == pytest.approx(1.0, abs=1e-6)


def test_hnsw_index_exists(db_session: Session) -> None:
    index_definition = db_session.execute(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_tickets_embedding'")
    ).scalar_one_or_none()

    assert index_definition is not None
    assert "hnsw" in index_definition.lower()
