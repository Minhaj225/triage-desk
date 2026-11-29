"""Read-side ticket queries: filters, keyset pagination, similarity and metrics."""

import base64
import binascii
import re
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from ml.taxonomy import CATEGORIES
from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, and_, func, literal, literal_column, or_, select
from sqlalchemy import cast as sql_cast
from sqlalchemy.orm import Session

from app.constants import (
    OPEN_STATUSES,
    PRIORITIES,
    TICKET_STATUSES,
    CategorySource,
    CustomerTier,
    Priority,
    TicketStatus,
)
from app.errors import ApiError
from app.models import Ticket, TicketEvent, User
from app.models.ticket import EMBEDDING_DIMENSIONS
from app.schemas.ticket import (
    AssigneeRead,
    HourlyCount,
    LatencySummary,
    MetricsSummary,
    SimilarTicket,
    TicketDetail,
    TicketEventRead,
    TicketPage,
    TicketSummary,
)

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100
SIMILAR_DEFAULT_LIMIT = 5
SIMILAR_MAX_LIMIT = 20

_CURSOR_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def encode_cursor(created_at: datetime, ticket_id: UUID) -> str:
    raw = f"{created_at.isoformat()}|{ticket_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    if not _CURSOR_PATTERN.fullmatch(cursor):
        raise ApiError(400, "invalid_cursor", "Cursor is invalid")
    padding = "=" * (-len(cursor) % 4)
    try:
        raw = base64.urlsafe_b64decode(cursor + padding).decode("utf-8")
        created_at_text, ticket_id_text = raw.split("|", 1)
        return datetime.fromisoformat(created_at_text), UUID(ticket_id_text)
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise ApiError(400, "invalid_cursor", "Cursor is invalid") from exc


def _summary(ticket: Ticket, assignee: User | None) -> TicketSummary:
    return TicketSummary(
        id=ticket.id,
        subject=ticket.subject,
        status=cast(TicketStatus, ticket.status),
        category=ticket.category,
        category_confidence=ticket.category_confidence,
        category_source=cast(CategorySource, ticket.category_source),
        priority=cast(Priority | None, ticket.priority),
        priority_reasons=list(ticket.priority_reasons or []),
        assignee=AssigneeRead.model_validate(assignee) if assignee is not None else None,
        duplicate_of_id=ticket.duplicate_of_id,
        cluster_id=ticket.cluster_id,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        triaged_at=ticket.triaged_at,
        due_at=ticket.due_at,
        sla_breached_at=ticket.sla_breached_at,
    )


def _detail(ticket: Ticket, assignee: User | None) -> TicketDetail:
    summary = _summary(ticket, assignee)
    return TicketDetail(
        **summary.model_dump(),
        source=ticket.source,
        external_id=ticket.external_id,
        body=ticket.body,
        requester_email=ticket.requester_email,
        customer_tier=cast(CustomerTier, ticket.customer_tier),
        category_scores=cast(dict[str, float] | None, ticket.category_scores),
        model_version=ticket.model_version,
        attempts=ticket.attempts,
        summary=ticket.summary,
    )


def get_ticket(db: Session, ticket_id: UUID) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ApiError(404, "not_found", "Ticket not found")
    return ticket


def get_ticket_detail(db: Session, ticket_id: UUID) -> TicketDetail:
    row = db.execute(
        select(Ticket, User)
        .outerjoin(User, User.id == Ticket.assignee_id)
        .where(Ticket.id == ticket_id)
    ).first()
    if row is None:
        raise ApiError(404, "not_found", "Ticket not found")
    return _detail(row[0], row[1])


def list_tickets(
    db: Session,
    *,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    assignee_id: UUID | None = None,
    cluster_id: UUID | None = None,
    q: str | None = None,
    cursor: str | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
) -> TicketPage:
    """Newest-first page, keyset-paginated on `(created_at, id)`."""
    conditions = []
    if status is not None:
        conditions.append(Ticket.status == status)
    if priority is not None:
        conditions.append(Ticket.priority == priority)
    if category is not None:
        conditions.append(Ticket.category == category)
    if assignee_id is not None:
        conditions.append(Ticket.assignee_id == assignee_id)
    if cluster_id is not None:
        conditions.append(Ticket.cluster_id == cluster_id)
    if q:
        conditions.append(Ticket.subject.icontains(q, autoescape=True))
    if cursor is not None:
        created_at, ticket_id = decode_cursor(cursor)
        conditions.append(
            or_(
                Ticket.created_at < created_at,
                and_(Ticket.created_at == created_at, Ticket.id < ticket_id),
            )
        )

    rows = db.execute(
        select(Ticket, User)
        .outerjoin(User, User.id == Ticket.assignee_id)
        .where(*conditions)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .limit(limit + 1)
    ).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = (
        encode_cursor(page_rows[-1][0].created_at, page_rows[-1][0].id)
        if has_more and page_rows
        else None
    )
    return TicketPage(
        items=[_summary(ticket, assignee) for ticket, assignee in page_rows],
        next_cursor=next_cursor,
    )


def list_events(db: Session, ticket_id: UUID) -> list[TicketEventRead]:
    get_ticket(db, ticket_id)
    events = db.scalars(
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket_id)
        .order_by(TicketEvent.created_at, TicketEvent.id)
    ).all()
    return [TicketEventRead.model_validate(event) for event in events]


def similar_tickets(
    db: Session, ticket_id: UUID, *, limit: int = SIMILAR_DEFAULT_LIMIT
) -> list[SimilarTicket]:
    ticket = get_ticket(db, ticket_id)
    if ticket.embedding is None:
        raise ApiError(
            409,
            "ticket_not_embedded",
            "Ticket has no embedding yet; it is still pending or failed",
        )

    distance = Ticket.embedding.op("<=>")(literal(ticket.embedding, Vector(EMBEDDING_DIMENSIONS)))
    rows = db.execute(
        select(
            Ticket.id,
            Ticket.subject,
            Ticket.status,
            Ticket.category,
            Ticket.priority,
            Ticket.duplicate_of_id,
            Ticket.created_at,
            sql_cast(distance, Float).label("distance"),
        )
        .where(Ticket.id != ticket_id, Ticket.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    ).all()
    return [
        SimilarTicket(
            id=row[0],
            subject=row[1],
            status=cast(TicketStatus, row[2]),
            category=row[3],
            priority=cast(Priority | None, row[4]),
            duplicate_of_id=row[5],
            created_at=row[6],
            similarity=1.0 - row[7],
        )
        for row in rows
    ]


def metrics_summary(
    db: Session,
    *,
    queue_depth: int | None,
    now: datetime | None = None,
) -> MetricsSummary:
    """Aggregate DB metrics plus the Redis queue depth passed by the caller."""
    moment = now or datetime.now(UTC)

    by_status = {status: 0 for status in TICKET_STATUSES}
    status_rows = db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all()
    by_status.update({str(key): int(count) for key, count in status_rows})

    by_priority = {priority: 0 for priority in PRIORITIES}
    priority_rows = db.execute(
        select(Ticket.priority, func.count())
        .where(Ticket.priority.is_not(None))
        .group_by(Ticket.priority)
    ).all()
    by_priority.update({str(key): int(count) for key, count in priority_rows if key is not None})

    by_category = {category: 0 for category in CATEGORIES}
    category_rows = db.execute(
        select(Ticket.category, func.count())
        .where(Ticket.category.is_not(None))
        .group_by(Ticket.category)
    ).all()
    by_category.update({str(key): int(count) for key, count in category_rows if key is not None})

    triage_seconds = sql_cast(func.extract("epoch", Ticket.triaged_at - Ticket.created_at), Float)
    latency_row = db.execute(
        select(
            func.percentile_cont(0.5).within_group(triage_seconds),
            func.percentile_cont(0.95).within_group(triage_seconds),
        ).where(Ticket.triaged_at.is_not(None))
    ).one()
    p50 = round(float(latency_row[0]) * 1000, 2) if latency_row[0] is not None else None
    p95 = round(float(latency_row[1]) * 1000, 2) if latency_row[1] is not None else None

    triaged_total = int(
        db.scalar(select(func.count()).select_from(Ticket).where(Ticket.triaged_at.is_not(None)))
        or 0
    )
    duplicates = int(
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.triaged_at.is_not(None), Ticket.duplicate_of_id.is_not(None))
        )
        or 0
    )
    duplicate_rate = round(duplicates / triaged_total, 4) if triaged_total else 0.0

    sla_breaches = int(
        db.scalar(
            select(func.count()).select_from(Ticket).where(Ticket.sla_breached_at.is_not(None))
        )
        or 0
    )

    hour_start = moment.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
    # `date_trunc('hour', ...)` must render as a literal, not a bind parameter,
    # otherwise PostgreSQL cannot match the GROUP BY expression.
    hour_bucket = func.date_trunc(literal_column("'hour'"), Ticket.created_at)
    hourly_rows = db.execute(
        select(hour_bucket, func.count())
        .where(Ticket.created_at >= hour_start)
        .group_by(hour_bucket)
    ).all()
    hourly = {
        row[0].astimezone(UTC).replace(minute=0, second=0, microsecond=0): int(row[1])
        for row in hourly_rows
    }
    buckets = [
        HourlyCount(hour=bucket, count=hourly.get(bucket, 0))
        for bucket in (hour_start + timedelta(hours=offset) for offset in range(24))
    ]

    total = int(db.scalar(select(func.count()).select_from(Ticket)) or 0)
    open_tickets = int(
        db.scalar(select(func.count()).select_from(Ticket).where(Ticket.status.in_(OPEN_STATUSES)))
        or 0
    )
    p1_open = int(
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.status.in_(OPEN_STATUSES), Ticket.priority == "p1")
        )
        or 0
    )

    return MetricsSummary(
        total_tickets=total,
        open_tickets=open_tickets,
        p1_open=p1_open,
        by_status=by_status,
        by_priority=by_priority,
        by_category=by_category,
        triage_latency=LatencySummary(p50_ms=p50, p95_ms=p95),
        duplicate_rate=duplicate_rate,
        queue_depth=queue_depth,
        sla_breaches=sla_breaches,
        tickets_per_hour=buckets,
    )
