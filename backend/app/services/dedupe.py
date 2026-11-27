"""pgvector nearest-neighbour lookup, duplicate linking and cluster surges."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, func, literal, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.orm import Session

from app.models import Ticket
from app.models.ticket import EMBEDDING_DIMENSIONS

NEIGHBOUR_LIMIT = 5
SURGE_WINDOW_MINUTES = 60


@dataclass(frozen=True, slots=True)
class Neighbour:
    id: UUID
    cluster_id: UUID | None
    similarity: float


@dataclass(frozen=True, slots=True)
class DedupeOutcome:
    """What the dedupe step decided for the ticket currently in the pipeline."""

    cluster_id: UUID
    duplicate_of_id: UUID | None
    similarity: float | None
    neighbours: tuple[Neighbour, ...]


def find_neighbours(
    db: Session,
    embedding: list[float],
    *,
    exclude_id: UUID,
    window_days: int,
    limit: int = NEIGHBOUR_LIMIT,
    now: datetime | None = None,
) -> list[Neighbour]:
    """Closest tickets in the dedupe window, nearest first (cosine similarity)."""
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(days=window_days)
    distance = Ticket.embedding.op("<=>")(literal(embedding, Vector(EMBEDDING_DIMENSIONS)))
    rows = db.execute(
        # Cast for the result processor: `<=>` inherits the vector type, which
        # would try to parse a scalar distance as a vector.
        select(Ticket.id, Ticket.cluster_id, sql_cast(distance, Float).label("distance"))
        .where(
            Ticket.id != exclude_id,
            Ticket.status != "failed",
            Ticket.embedding.is_not(None),
            Ticket.created_at >= cutoff,
        )
        .order_by(distance)
        .limit(limit)
    ).all()
    return [
        Neighbour(
            id=ticket_id,
            cluster_id=cluster_id,
            # Cosine distance is computed in SQL; similarity in Python so the
            # numeric literal is never coerced to the vector type.
            similarity=1.0 - similarity,
        )
        for ticket_id, cluster_id, similarity in rows
    ]


def resolve_cluster(
    db: Session,
    embedding: list[float],
    *,
    ticket_id: UUID,
    threshold: float,
    window_days: int,
    now: datetime | None = None,
) -> DedupeOutcome:
    """Link to the nearest ticket at or above `threshold`, else start a cluster."""
    neighbours = find_neighbours(
        db, embedding, exclude_id=ticket_id, window_days=window_days, now=now
    )
    if neighbours and neighbours[0].similarity >= threshold:
        top = neighbours[0]
        return DedupeOutcome(
            cluster_id=top.cluster_id or top.id,
            duplicate_of_id=top.id,
            similarity=top.similarity,
            neighbours=tuple(neighbours),
        )
    return DedupeOutcome(
        cluster_id=ticket_id,
        duplicate_of_id=None,
        similarity=neighbours[0].similarity if neighbours else None,
        neighbours=tuple(neighbours),
    )


def cluster_size_recent(
    db: Session,
    cluster_id: UUID,
    *,
    exclude_id: UUID,
    within_minutes: int = SURGE_WINDOW_MINUTES,
    now: datetime | None = None,
) -> int:
    """Tickets in the cluster inside the surge window, counting the current one."""
    moment = now or datetime.now(UTC)
    cutoff = moment - timedelta(minutes=within_minutes)
    others = int(
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(
                Ticket.cluster_id == cluster_id,
                Ticket.id != exclude_id,
                Ticket.created_at >= cutoff,
            )
        )
        or 0
    )
    return others + 1
