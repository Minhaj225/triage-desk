"""Producer helper: enqueueing must never fail the ingest request."""

from uuid import UUID

from kombu.exceptions import OperationalError

from app.logging import get_logger
from app.workers.celery_app import celery_app

logger = get_logger("workers.queue")


def enqueue_process_ticket(ticket_id: UUID) -> bool:
    """Enqueue after the intake commit; log instead of failing the request."""
    try:
        celery_app.send_task(
            "app.workers.tasks.process_ticket",
            args=[str(ticket_id)],
            retry=False,
        )
    except (OperationalError, OSError, ConnectionError) as exc:
        logger.warning(
            "enqueue_failed",
            ticket_id=str(ticket_id),
            error_type=type(exc).__name__,
        )
        return False
    logger.info("ticket_enqueued", ticket_id=str(ticket_id))
    return True
