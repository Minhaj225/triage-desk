from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from app.models.ticket import EMBEDDING_DIMENSIONS
from app.services import dedupe
from sqlalchemy.orm import Session


def vector(*values: float) -> list[float]:
    padded = [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]
    return padded


NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
THRESHOLD = 0.81


def resolve(
    db: Session, ticket_id: Any, embedding: list[float], *, window_days: int = 30
) -> dedupe.DedupeOutcome:
    return dedupe.resolve_cluster(
        db,
        embedding,
        ticket_id=ticket_id,
        threshold=THRESHOLD,
        window_days=window_days,
        now=NOW,
    )


def test_identical_ticket_is_linked_to_the_original(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    original = make_ticket(
        status="triaged", embedding=vector(1.0), created_at=NOW - timedelta(minutes=5)
    )
    current = make_ticket(created_at=NOW)

    outcome = resolve(db_session, current.id, vector(1.0))

    assert outcome.duplicate_of_id == original.id
    assert outcome.cluster_id == original.id
    assert outcome.similarity == pytest.approx(1.0)


def test_duplicate_inherits_the_existing_cluster(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    cluster_id = uuid4()
    original = make_ticket(
        status="assigned",
        embedding=vector(1.0),
        cluster_id=cluster_id,
        created_at=NOW - timedelta(minutes=5),
    )
    current = make_ticket(created_at=NOW)

    outcome = resolve(db_session, current.id, vector(1.0))

    assert outcome.duplicate_of_id == original.id
    assert outcome.cluster_id == cluster_id


def test_unrelated_ticket_starts_its_own_cluster(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    make_ticket(status="triaged", embedding=vector(1.0), created_at=NOW - timedelta(minutes=5))
    current = make_ticket(created_at=NOW)

    outcome = resolve(db_session, current.id, vector(0.0, 1.0))

    assert outcome.duplicate_of_id is None
    assert outcome.cluster_id == current.id


def test_similarity_below_threshold_is_not_a_duplicate(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    # cosine similarity 0.8 < 0.81
    make_ticket(
        status="triaged",
        embedding=vector(1.0),
        created_at=NOW - timedelta(minutes=5),
    )
    current = make_ticket(created_at=NOW)

    outcome = resolve(db_session, current.id, vector(0.8, 0.6))

    assert outcome.duplicate_of_id is None
    assert outcome.similarity == pytest.approx(0.8)


def test_old_failed_and_self_tickets_are_excluded(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    make_ticket(
        status="triaged",
        embedding=vector(1.0),
        created_at=NOW - timedelta(days=40),
    )
    make_ticket(status="failed", embedding=vector(1.0), created_at=NOW - timedelta(minutes=5))
    current = make_ticket(embedding=vector(1.0), created_at=NOW)

    outcome = resolve(db_session, current.id, vector(1.0))

    assert outcome.duplicate_of_id is None
    assert outcome.neighbours == ()


def test_neighbours_are_ordered_and_bounded(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    current = make_ticket(created_at=NOW)
    for index, similarity_vector in enumerate(
        [
            vector(0.0, 1.0),
            vector(0.6, 0.8),
            vector(1.0),
            vector(0.8, 0.6),
            vector(0.9, 0.435),
            vector(0.7),
        ]
    ):
        make_ticket(
            status="triaged",
            embedding=similarity_vector,
            created_at=NOW - timedelta(minutes=index + 1),
        )

    neighbours = dedupe.find_neighbours(
        db_session, vector(1.0), exclude_id=current.id, window_days=30, now=NOW
    )

    assert len(neighbours) == dedupe.NEIGHBOUR_LIMIT
    similarities = [neighbour.similarity for neighbour in neighbours]
    assert similarities == sorted(similarities, reverse=True)
    assert current.id not in {neighbour.id for neighbour in neighbours}


def test_cluster_surge_counts_inside_the_window(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    cluster_id = uuid4()
    make_ticket(cluster_id=cluster_id, created_at=NOW - timedelta(minutes=10))
    make_ticket(cluster_id=cluster_id, created_at=NOW - timedelta(minutes=50))
    make_ticket(cluster_id=cluster_id, created_at=NOW - timedelta(hours=2))
    current = make_ticket(cluster_id=cluster_id, created_at=NOW)

    count = dedupe.cluster_size_recent(db_session, cluster_id, exclude_id=current.id, now=NOW)

    assert count == 3


def test_new_cluster_surge_counts_only_the_ticket(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    current = make_ticket(created_at=NOW)

    assert dedupe.cluster_size_recent(db_session, current.id, exclude_id=current.id, now=NOW) == 1
