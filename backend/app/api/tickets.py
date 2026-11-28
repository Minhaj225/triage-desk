from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Query, Response, status
from ml.taxonomy import CATEGORIES

from app.api.responses import ADMIN_RESPONSES, UNAUTHORIZED_RESPONSES
from app.constants import Priority, TicketStatus
from app.deps import AdminUser, ApiKeyAuth, CurrentUser, DatabaseSession
from app.errors import ApiError
from app.metrics import INGEST_TOTAL
from app.schemas.errors import ErrorResponse
from app.schemas.ticket import (
    SimilarTicket,
    TicketAccepted,
    TicketCreate,
    TicketDetail,
    TicketEventRead,
    TicketPage,
    TicketUpdate,
)
from app.services import ticket_queries
from app.services import tickets as ticket_service
from app.workers import queue

router = APIRouter(prefix="/tickets", tags=["tickets"])

MAX_IDEMPOTENCY_KEY_LENGTH = 200
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Ticket not found"}
}
TICKET_READ_RESPONSES: dict[int | str, dict[str, Any]] = {
    **UNAUTHORIZED_RESPONSES,
    **NOT_FOUND_RESPONSE,
}


@router.post(
    "",
    response_model=TicketAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **UNAUTHORIZED_RESPONSES,
        200: {"model": TicketAccepted, "description": "Idempotent repeat of an accepted ticket"},
        422: {"model": ErrorResponse, "description": "Invalid ticket payload"},
        429: {
            "model": ErrorResponse,
            "description": "Per-API-key rate limit exceeded (see Retry-After)",
        },
    },
    summary="Ingest a ticket",
)
def create_ticket(
    payload: TicketCreate,
    db: DatabaseSession,
    api_key: ApiKeyAuth,
    background_tasks: BackgroundTasks,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> TicketAccepted:
    if idempotency_key is not None and len(idempotency_key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise ApiError(
            400,
            "bad_request",
            f"Idempotency-Key must be at most {MAX_IDEMPOTENCY_KEY_LENGTH} characters",
        )

    outcome = ticket_service.ingest_ticket(
        db,
        payload,
        source="api",
        api_key_id=api_key.id,
        idempotency_key=idempotency_key,
        actor=f"api_key:{api_key.id}",
    )
    INGEST_TOTAL.labels(source="api", result="accepted" if outcome.created else "replayed").inc()
    if outcome.created:
        # Post-commit, after the response: a slow or down broker must not hold
        # ingest open, and the sweeper recovers any ticket left pending.
        background_tasks.add_task(queue.enqueue_process_ticket, outcome.ticket.id)
        response.status_code = status.HTTP_202_ACCEPTED
    else:
        response.status_code = status.HTTP_200_OK

    return TicketAccepted.model_validate({"id": outcome.ticket.id, "status": outcome.ticket.status})


@router.get(
    "",
    response_model=TicketPage,
    responses=UNAUTHORIZED_RESPONSES,
    summary="List tickets with filters and cursor pagination",
)
def list_tickets(
    db: DatabaseSession,
    _user: CurrentUser,
    status_filter: Annotated[TicketStatus | None, Query(alias="status")] = None,
    priority: Annotated[Priority | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=50)] = None,
    assignee_id: Annotated[UUID | None, Query()] = None,
    cluster_id: Annotated[UUID | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[
        int, Query(ge=1, le=ticket_queries.MAX_PAGE_SIZE)
    ] = ticket_queries.DEFAULT_PAGE_SIZE,
) -> TicketPage:
    if category is not None and category not in CATEGORIES:
        raise ApiError(
            422,
            "validation_error",
            "Unknown category",
            details=[{"category": category, "allowed": list(CATEGORIES)}],
        )
    return ticket_queries.list_tickets(
        db,
        status=status_filter,
        priority=priority,
        category=category,
        assignee_id=assignee_id,
        cluster_id=cluster_id,
        q=q,
        cursor=cursor,
        limit=limit,
    )


@router.get(
    "/{ticket_id}",
    response_model=TicketDetail,
    responses=TICKET_READ_RESPONSES,
    summary="Get one ticket with model output and duplicate/cluster info",
)
def get_ticket(ticket_id: UUID, db: DatabaseSession, _user: CurrentUser) -> TicketDetail:
    return ticket_queries.get_ticket_detail(db, ticket_id)


@router.patch(
    "/{ticket_id}",
    response_model=TicketDetail,
    responses={
        **TICKET_READ_RESPONSES,
        409: {"model": ErrorResponse, "description": "Invalid status transition"},
        422: {"model": ErrorResponse, "description": "Invalid update payload or assignee"},
    },
    summary="Update status, assignee, category or priority",
)
def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdate,
    db: DatabaseSession,
    user: CurrentUser,
) -> TicketDetail:
    ticket = ticket_queries.get_ticket(db, ticket_id)
    ticket_service.apply_ticket_update(db, ticket, payload, actor=f"user:{user.id}")
    return ticket_queries.get_ticket_detail(db, ticket_id)


@router.get(
    "/{ticket_id}/events",
    response_model=list[TicketEventRead],
    responses=TICKET_READ_RESPONSES,
    summary="Ticket timeline",
)
def list_ticket_events(
    ticket_id: UUID, db: DatabaseSession, _user: CurrentUser
) -> list[TicketEventRead]:
    return ticket_queries.list_events(db, ticket_id)


@router.get(
    "/{ticket_id}/similar",
    response_model=list[SimilarTicket],
    responses={
        **TICKET_READ_RESPONSES,
        409: {"model": ErrorResponse, "description": "Ticket has no embedding yet"},
    },
    summary="Nearest tickets by embedding similarity",
)
def similar_tickets(
    ticket_id: UUID,
    db: DatabaseSession,
    _user: CurrentUser,
    limit: Annotated[
        int, Query(ge=1, le=ticket_queries.SIMILAR_MAX_LIMIT)
    ] = ticket_queries.SIMILAR_DEFAULT_LIMIT,
) -> list[SimilarTicket]:
    return ticket_queries.similar_tickets(db, ticket_id, limit=limit)


@router.post(
    "/{ticket_id}/retry",
    response_model=TicketAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **ADMIN_RESPONSES,
        **NOT_FOUND_RESPONSE,
        409: {"model": ErrorResponse, "description": "Ticket is not in status failed"},
    },
    summary="Re-queue a failed ticket (admin)",
)
def retry_ticket(
    ticket_id: UUID,
    db: DatabaseSession,
    admin: AdminUser,
    background_tasks: BackgroundTasks,
) -> TicketAccepted:
    ticket = ticket_service.retry_failed_ticket(db, ticket_id, actor=f"user:{admin.id}")
    background_tasks.add_task(queue.enqueue_process_ticket, ticket.id)
    return TicketAccepted.model_validate({"id": ticket.id, "status": ticket.status})
