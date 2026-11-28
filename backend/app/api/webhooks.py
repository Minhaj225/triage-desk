from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, Request, Response, status
from pydantic import ValidationError

from app.api.responses import UNAUTHORIZED_RESPONSES
from app.config import get_settings
from app.deps import DatabaseSession
from app.errors import ApiError
from app.metrics import INGEST_TOTAL
from app.schemas.errors import ErrorResponse
from app.schemas.ticket import TicketAccepted, TicketCreate
from app.services import tickets as ticket_service
from app.services.webhooks import verify_payload
from app.workers import queue

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

SOURCE = "webhook:generic"


@router.post(
    "/generic",
    response_model=TicketAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        **UNAUTHORIZED_RESPONSES,
        200: {"model": TicketAccepted, "description": "Idempotent repeat"},
        422: {"model": ErrorResponse, "description": "Invalid ticket payload"},
    },
    summary="Ingest a ticket from a signed webhook",
)
async def generic_webhook(
    request: Request,
    db: DatabaseSession,
    background_tasks: BackgroundTasks,
    response: Response,
    timestamp: Annotated[str | None, Header(alias="X-Timestamp")] = None,
    signature: Annotated[str | None, Header(alias="X-Signature")] = None,
) -> TicketAccepted:
    body = await request.body()
    settings = get_settings()
    verify_payload(
        timestamp=timestamp,
        signature=signature,
        body=body,
        secret=settings.webhook_secret.get_secret_value(),
    )

    try:
        payload = TicketCreate.model_validate_json(body)
    except ValidationError as exc:
        raise ApiError(
            422,
            "validation_error",
            "Request validation failed",
            details=[
                {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
                for error in exc.errors()
            ],
        ) from exc

    outcome = ticket_service.ingest_ticket(
        db,
        payload,
        source=SOURCE,
        actor="webhook:generic",
    )
    INGEST_TOTAL.labels(source=SOURCE, result="accepted" if outcome.created else "replayed").inc()
    if outcome.created:
        # Post-commit, after the response: a slow broker must not stall the webhook.
        background_tasks.add_task(queue.enqueue_process_ticket, outcome.ticket.id)
        response.status_code = status.HTTP_202_ACCEPTED
    else:
        response.status_code = status.HTTP_200_OK

    return TicketAccepted.model_validate({"id": outcome.ticket.id, "status": outcome.ticket.status})
