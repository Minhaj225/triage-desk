"""One-shot, best-effort summaries that never change triage state."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.logging import get_logger
from app.metrics import LLM_SUMMARIES_TOTAL
from app.models import Ticket, TicketEvent
from app.services.llm import LlmError, LlmProvider, get_provider
from app.services.llm.base import LlmCircuitOpen

logger = get_logger("services.summaries")

SUMMARY_EVENT = "summarized"
SUMMARISABLE_STATUSES = {"triaged", "assigned", "in_progress", "resolved", "closed"}


def summarize_ticket(
    db: Session,
    ticket_id: UUID,
    *,
    provider: LlmProvider | None = None,
) -> str:
    """Store one provider summary for a triaged ticket.

    Returns ``summarized``, ``exists``, ``empty``, ``failed``, ``disabled``,
    ``not_triaged`` or ``missing``. Provider failures are swallowed by design:
    the ticket's triage result must not depend on an optional summary.
    """
    active = provider or get_provider()
    if active.name == "none":
        return "disabled"

    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id).with_for_update())
    if ticket is None:
        return "missing"
    if ticket.summary:
        return "exists"
    if ticket.triaged_at is None or ticket.status not in SUMMARISABLE_STATUSES:
        return "not_triaged"

    text = f"{ticket.subject}\n{ticket.body}"
    try:
        summary = active.summarize(text)
    except LlmCircuitOpen as exc:
        LLM_SUMMARIES_TOTAL.labels(provider=active.name, result="circuit_open").inc()
        logger.warning("llm_circuit_open", ticket_id=str(ticket_id), error=str(exc))
        return "failed"
    except LlmError as exc:
        LLM_SUMMARIES_TOTAL.labels(provider=active.name, result="failed").inc()
        logger.warning(
            "llm_summary_failed",
            ticket_id=str(ticket_id),
            provider=active.name,
            error_type=type(exc).__name__,
        )
        return "failed"

    if not summary:
        LLM_SUMMARIES_TOTAL.labels(provider=active.name, result="empty").inc()
        return "empty"

    ticket.summary = summary
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            type=SUMMARY_EVENT,
            payload={"provider": active.name, "model": active.model},
            actor="system",
        )
    )
    # The task session does not commit implicitly; a summary only exists once
    # this succeeds, and the event is written in the same transaction.
    db.commit()
    LLM_SUMMARIES_TOTAL.labels(provider=active.name, result="summarized").inc()
    logger.info(
        "ticket_summarized",
        ticket_id=str(ticket_id),
        provider=active.name,
        chars=len(summary),
    )
    return "summarized"
