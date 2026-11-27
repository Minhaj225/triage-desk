"""The triage pipeline: claim, embed, classify, dedupe, prioritise, assign, finalise."""

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from random import Random
from uuid import UUID

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.logging import get_logger
from app.metrics import TRIAGE_DURATION, TRIAGE_TOTAL
from app.models import Ticket
from app.services import assignment, dedupe, sla, triage
from app.services import priority as priority_rules
from app.services.classifier import ClassifierError, Prediction, get_classifier
from app.services.embeddings import get_embedder
from app.services.text_prep import prepare_text

logger = get_logger("services.pipeline")

RETRY_BASE_SECONDS = 2.0
RETRY_MAX_SECONDS = 60.0
RETRY_JITTER_FRACTION = 0.25


class TransientPipelineError(RuntimeError):
    """A retryable failure (model load, broker/DB blip); carries the attempt count."""

    def __init__(self, message: str, *, attempt: int) -> None:
        super().__init__(message)
        self.attempt = attempt


@dataclass(frozen=True, slots=True)
class TriageResult:
    status: str
    category: str
    priority: str
    assignee_id: UUID | None
    duplicate_of_id: UUID | None


def retry_countdown(attempt: int, *, rng: Random | None = None) -> float:
    """Exponential backoff with jitter for attempt 1, 2, ... (capped)."""
    exponent = max(attempt - 1, 0)
    delay = min(RETRY_BASE_SECONDS * (2**exponent), RETRY_MAX_SECONDS)
    jitter = (rng or Random()).uniform(0.0, delay * RETRY_JITTER_FRACTION)
    return float(delay) + float(jitter)


def _category_decision(
    prediction: Prediction, threshold: float
) -> tuple[str, float, tuple[str, ...]]:
    """Below the confidence threshold the ticket becomes `other` (review flag)."""
    if prediction.confidence < threshold:
        return (
            "other",
            prediction.confidence,
            (f"Low classification confidence ({prediction.confidence:.2f} < {threshold:.2f})",),
        )
    return prediction.category, prediction.confidence, ()


def triage_ticket(
    db: Session, ticket_id: UUID, *, now: datetime | None = None
) -> TriageResult | None:
    """Run the full pipeline for one ticket; None when another worker owns it."""
    settings = get_settings()
    moment = now or datetime.now(UTC)

    if not triage.claim_ticket(db, ticket_id):
        TRIAGE_TOTAL.labels(outcome="skipped").inc()
        return None

    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        logger.error("ticket_vanished_after_claim", ticket_id=str(ticket_id))
        return None
    # The claim updated `status`/`attempts` with SQL; sessions use
    # expire_on_commit=False, so force the fresh row before using those fields.
    db.refresh(ticket)

    started = time.perf_counter()
    try:
        text = prepare_text(ticket.subject, ticket.body)
        embedding = get_embedder().embed_one(text)
        prediction = get_classifier().predict_from_embedding(embedding)
        category, confidence, extra_reasons = _category_decision(
            prediction, settings.classifier_min_confidence
        )

        dedupe_outcome = dedupe.resolve_cluster(
            db,
            embedding,
            ticket_id=ticket.id,
            threshold=settings.dedupe_threshold,
            window_days=settings.dedupe_window_days,
            now=moment,
        )
        surge_count = dedupe.cluster_size_recent(
            db, dedupe_outcome.cluster_id, exclude_id=ticket.id, now=moment
        )
        decision = priority_rules.assess(
            category=category,
            customer_tier=ticket.customer_tier,
            text=text,
            surge_count=surge_count,
            extra_reasons=extra_reasons,
        )
        assignee_id = assignment.choose_assignee(
            db,
            category=category,
            duplicate_of_id=dedupe_outcome.duplicate_of_id,
        )
        status = "assigned" if assignee_id is not None else "triaged"

        finalised = triage.finalise_ticket(
            db,
            ticket.id,
            status=status,
            category=category,
            category_confidence=confidence,
            category_scores={
                alternative.category: round(alternative.probability, 4)
                for alternative in prediction.alternatives
            },
            priority=decision.priority,
            priority_score=decision.score,
            priority_reasons=list(decision.reasons),
            embedding=embedding,
            assignee_id=assignee_id,
            duplicate_of_id=dedupe_outcome.duplicate_of_id,
            duplicate_similarity=dedupe_outcome.similarity,
            cluster_id=dedupe_outcome.cluster_id,
            due_at=sla.due_at_for(decision.priority, now=moment),
            model_version=prediction.version,
            now=moment,
        )
    except (ClassifierError, OperationalError, TimeoutError, OSError) as exc:
        logger.warning(
            "triage_transient_failure",
            ticket_id=str(ticket_id),
            attempt=ticket.attempts,
            error_type=type(exc).__name__,
        )
        raise TransientPipelineError(
            f"{type(exc).__name__}: {exc}", attempt=ticket.attempts
        ) from exc
    except Exception:
        logger.exception(
            "triage_step_failed",
            ticket_id=str(ticket_id),
            attempt=ticket.attempts,
        )
        raise

    if not finalised:
        logger.info("triage_lost_finalise_race", ticket_id=str(ticket_id))
        TRIAGE_TOTAL.labels(outcome="skipped").inc()
        return None

    TRIAGE_DURATION.observe(time.perf_counter() - started)
    TRIAGE_TOTAL.labels(outcome=status).inc()
    logger.info(
        "ticket_triaged",
        ticket_id=str(ticket_id),
        category=category,
        confidence=round(confidence, 4),
        priority=decision.priority,
        score=decision.score,
        duplicate_of=(
            str(dedupe_outcome.duplicate_of_id) if dedupe_outcome.duplicate_of_id else None
        ),
        assignee_id=str(assignee_id) if assignee_id else None,
    )
    return TriageResult(
        status=status,
        category=category,
        priority=decision.priority,
        assignee_id=assignee_id,
        duplicate_of_id=dedupe_outcome.duplicate_of_id,
    )
