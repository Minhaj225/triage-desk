from uuid import UUID

from celery import shared_task

from app.config import get_settings
from app.db import session_scope
from app.logging import get_logger
from app.services import triage
from app.workers import queue

logger = get_logger("workers.tasks")
settings = get_settings()


@shared_task(name="app.workers.tasks.process_ticket", bind=True)
def process_ticket(self: object, ticket_id: str) -> str:
    """Stub triage task: claim with CAS, then mark triaged with placeholders."""
    ticket_uuid = UUID(ticket_id)
    with session_scope() as db:
        if not triage.claim_ticket(db, ticket_uuid):
            logger.info("ticket_not_claimable", ticket_id=ticket_id)
            return "skipped"
        completed = triage.finalise_stub(db, ticket_uuid)
    if completed:
        logger.info("ticket_triaged", ticket_id=ticket_id)
        return "triaged"
    return "skipped"


@shared_task(name="app.workers.tasks.sweep_stuck_tickets")
def sweep_stuck_tickets() -> int:
    """Re-enqueue tickets abandoned by the API or a crashed worker."""
    with session_scope() as db:
        ticket_ids = triage.find_stuck_ticket_ids(db)
    for ticket_id in ticket_ids:
        queue.enqueue_process_ticket(ticket_id)
    if ticket_ids:
        logger.info("sweeper_requeued", count=len(ticket_ids))
    return len(ticket_ids)
