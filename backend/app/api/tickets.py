from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, Response, status

from app.api.responses import UNAUTHORIZED_RESPONSES
from app.deps import ApiKeyAuth, DatabaseSession
from app.errors import ApiError
from app.schemas.errors import ErrorResponse
from app.schemas.ticket import TicketAccepted, TicketCreate
from app.services import tickets as ticket_service
from app.workers import queue

router = APIRouter(prefix="/tickets", tags=["tickets"])

MAX_IDEMPOTENCY_KEY_LENGTH = 200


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
    if outcome.created:
        # Post-commit, after the response: a slow or down broker must not hold
        # ingest open, and the sweeper recovers any ticket left pending.
        background_tasks.add_task(queue.enqueue_process_ticket, outcome.ticket.id)
        response.status_code = status.HTTP_202_ACCEPTED
    else:
        response.status_code = status.HTTP_200_OK

    return TicketAccepted.model_validate({"id": outcome.ticket.id, "status": outcome.ticket.status})
