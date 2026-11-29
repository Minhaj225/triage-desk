from typing import Any
from uuid import UUID

from celery import shared_task

from app.config import get_settings
from app.db import session_scope
from app.logging import get_logger
from app.metrics import FAILURES_TOTAL, SLA_BREACHES_TOTAL
from app.services import pipeline, summaries, triage
from app.services import sla as sla_service
from app.workers import queue

logger = get_logger("workers.tasks")
settings = get_settings()

PROCESS_TASK_NAME = "app.workers.tasks.process_ticket"
SWEEPER_TASK_NAME = "app.workers.tasks.sweep_stuck_tickets"
SLA_TASK_NAME = "app.workers.tasks.scan_sla"
SUMMARY_TASK_NAME = "app.workers.tasks.summarize_ticket"


def _record_failure(ticket_id: UUID, exc: BaseException, attempt: int | None) -> None:
    with session_scope() as db:
        recorded = triage.record_failure(
            db,
            ticket_id,
            task=PROCESS_TASK_NAME,
            error=f"{type(exc).__name__}: {exc}",
            attempt=attempt,
        )
    if recorded:
        FAILURES_TOTAL.labels(task="process_ticket").inc()
        logger.error(
            "ticket_failed",
            ticket_id=str(ticket_id),
            attempt=attempt,
            error_type=type(exc).__name__,
        )


@shared_task(name=PROCESS_TASK_NAME, bind=True)
def process_ticket(self: Any, ticket_id: str) -> str:
    """Run the triage pipeline; retry transient failures with backoff, then fail."""
    ticket_uuid = UUID(ticket_id)
    try:
        with session_scope() as db:
            result = pipeline.triage_ticket(db, ticket_uuid)
    except pipeline.TransientPipelineError as exc:
        if exc.attempt >= settings.max_task_retries:
            _record_failure(ticket_uuid, exc, exc.attempt)
            return "failed"
        with session_scope() as db:
            triage.release_claim(db, ticket_uuid)
        countdown = pipeline.retry_countdown(exc.attempt)
        logger.warning(
            "ticket_retry_scheduled",
            ticket_id=ticket_id,
            attempt=exc.attempt,
            countdown=round(countdown, 2),
        )
        raise self.retry(
            exc=exc, countdown=countdown, max_retries=settings.max_task_retries
        ) from exc
    except Exception as exc:
        _record_failure(ticket_uuid, exc, None)
        return "failed"

    if result is None:
        logger.info("ticket_not_claimable", ticket_id=ticket_id)
        return "skipped"
    if result.status in {"triaged", "assigned"}:
        # Best effort and off the critical path: a broker or provider failure
        # must never change the triage outcome.
        queue.enqueue_summarize_ticket(ticket_uuid)
    return result.status


@shared_task(name=SWEEPER_TASK_NAME)
def sweep_stuck_tickets() -> int:
    """Re-enqueue tickets abandoned by the API or a crashed worker."""
    with session_scope() as db:
        ticket_ids = triage.find_stuck_ticket_ids(db)
    for ticket_id in ticket_ids:
        queue.enqueue_process_ticket(ticket_id)
    if ticket_ids:
        logger.info("sweeper_requeued", count=len(ticket_ids))
    return len(ticket_ids)


@shared_task(name=SUMMARY_TASK_NAME)
def summarize_ticket(ticket_id: str) -> str:
    """Generate an optional summary after triage; never retried or surfaced."""
    try:
        with session_scope() as db:
            outcome = summaries.summarize_ticket(db, UUID(ticket_id))
    except Exception as exc:
        logger.error(
            "ticket_summary_error",
            ticket_id=ticket_id,
            error_type=type(exc).__name__,
        )
        return "failed"
    return outcome


@shared_task(name=SLA_TASK_NAME)
def scan_sla() -> int:
    """Flag tickets past their due time and count the new breaches."""
    with session_scope() as db:
        breached = sla_service.scan_breaches(db)
    if breached:
        SLA_BREACHES_TOTAL.inc(len(breached))
        logger.info("sla_breaches_flagged", count=len(breached))
    return len(breached)
