from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from app.models import FailedJob, TicketEvent
from app.models.ticket import EMBEDDING_DIMENSIONS
from app.services import pipeline, triage
from app.services.classifier import Alternative, ClassifierError, Prediction
from app.workers import tasks
from sqlalchemy import func, select
from sqlalchemy.orm import Session

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)
CATEGORY_SCORES = {"billing": 0.9, "other": 0.1}


def vector(*values: float) -> list[float]:
    return [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]


@dataclass
class FakeEmbedder:
    embedding: list[float] = field(default_factory=lambda: vector(1.0))
    error: Exception | None = None

    def embed_one(self, _text: str) -> list[float]:
        if self.error is not None:
            raise self.error
        return self.embedding


@dataclass
class FakeClassifier:
    category: str = "billing"
    confidence: float = 0.9

    def predict_from_embedding(self, _embedding: list[float]) -> Prediction:
        return Prediction(
            category=self.category,
            confidence=self.confidence,
            threshold=0.39,
            alternatives=(
                Alternative(category=self.category, probability=self.confidence),
                Alternative(category="other", probability=1.0 - self.confidence),
            ),
            version="test-v1",
        )


@pytest.fixture()
def fakes(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    embedder = FakeEmbedder()
    classifier = FakeClassifier()
    monkeypatch.setattr(pipeline, "get_embedder", lambda: embedder)
    monkeypatch.setattr(pipeline, "get_classifier", lambda: classifier)
    return SimpleNamespace(embedder=embedder, classifier=classifier)


@pytest.fixture()
def task_session(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    @contextmanager
    def scope() -> Iterator[Session]:
        yield db_session

    monkeypatch.setattr(tasks, "session_scope", scope)
    yield db_session


def event_types(db: Session, ticket_id: UUID) -> list[str]:
    return list(
        db.scalars(
            select(TicketEvent.type)
            .where(TicketEvent.ticket_id == ticket_id)
            .order_by(TicketEvent.id)
        ).all()
    )


def billing_ticket(make_ticket: Callable[..., Any], **overrides: Any) -> Any:
    defaults: dict[str, Any] = {
        "subject": "Charged twice for March invoice",
        "body": "There are two charges on my card for the same invoice.",
        "customer_tier": "free",
        "created_at": NOW,
    }
    defaults.update(overrides)
    return make_ticket(**defaults)


def test_pipeline_triages_and_assigns_a_ticket(
    db_session: Session,
    make_user: Callable[..., Any],
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    agent = make_user(email="billing@example.com", skills=["billing"])
    ticket = billing_ticket(make_ticket)

    result = pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    assert result is not None
    assert result.category == "billing"
    db_session.refresh(ticket)
    assert ticket.status == "assigned"
    assert ticket.assignee_id == agent.id
    assert ticket.category == "billing"
    assert ticket.category_confidence == pytest.approx(0.9)
    assert ticket.category_scores == CATEGORY_SCORES
    assert ticket.priority == "p2"
    assert ticket.priority_reasons == [
        "Critical keywords 'charged twice' (+3)",
        "Category billing (+1)",
    ]
    assert ticket.cluster_id == ticket.id
    assert ticket.duplicate_of_id is None
    assert ticket.due_at == NOW + timedelta(minutes=240)
    assert ticket.triaged_at == NOW
    assert ticket.model_version == "test-v1"
    assert event_types(db_session, ticket.id) == ["processing", "triaged", "assigned"]


def test_pipeline_is_idempotent_on_double_execution(
    db_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    ticket = billing_ticket(make_ticket)

    first = pipeline.triage_ticket(db_session, ticket.id, now=NOW)
    second = pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    assert first is not None
    assert second is None
    assert event_types(db_session, ticket.id).count("triaged") == 1


def test_duplicate_ticket_links_to_the_original_and_goes_to_its_assignee(
    db_session: Session,
    make_user: Callable[..., Any],
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    agent = make_user(email="billing@example.com", skills=["billing"])
    original = billing_ticket(
        make_ticket,
        status="in_progress",
        assignee_id=agent.id,
        embedding=vector(1.0),
        created_at=NOW - timedelta(minutes=5),
    )
    # Finalising the first ticket of a cluster points it at itself.
    original.cluster_id = original.id
    db_session.flush()
    billing_ticket(
        make_ticket,
        status="assigned",
        cluster_id=original.id,
        embedding=vector(1.0),
        created_at=NOW - timedelta(minutes=4),
    )
    billing_ticket(
        make_ticket,
        status="assigned",
        cluster_id=original.id,
        embedding=vector(1.0),
        created_at=NOW - timedelta(minutes=3),
    )
    ticket = billing_ticket(make_ticket)

    result = pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    assert result is not None
    assert result.duplicate_of_id == original.id
    db_session.refresh(ticket)
    assert ticket.duplicate_of_id == original.id
    assert ticket.cluster_id == original.id
    assert ticket.assignee_id == agent.id
    assert ticket.priority == "p1"
    assert "Surge: 4 tickets in the cluster within 60 minutes (+2)" in ticket.priority_reasons
    assert "duplicate_detected" in event_types(db_session, ticket.id)


def test_low_confidence_falls_back_to_other(
    db_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.classifier.confidence = 0.2
    ticket = billing_ticket(make_ticket)

    pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    db_session.refresh(ticket)
    assert ticket.category == "other"
    assert ticket.category_confidence == pytest.approx(0.2)
    assert ticket.category_scores == {"billing": 0.2, "other": 0.8}
    assert ticket.priority_reasons[0] == "Low classification confidence (0.20 < 0.39)"


def test_skilled_agent_is_preferred_over_an_idle_unskilled_one(
    db_session: Session,
    make_user: Callable[..., Any],
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    billing_agent = make_user(email="billing@example.com", skills=["billing"])
    make_user(email="outage@example.com", skills=["outage"])
    make_ticket(assignee_id=billing_agent.id, status="assigned")
    ticket = billing_ticket(make_ticket)

    pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    db_session.refresh(ticket)
    assert ticket.assignee_id == billing_agent.id
    assert ticket.status == "assigned"


def test_no_agents_leaves_the_ticket_triaged(
    db_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    ticket = billing_ticket(make_ticket)

    pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    db_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert ticket.assignee_id is None
    assert event_types(db_session, ticket.id) == ["processing", "triaged"]


def test_transient_failure_raises_with_the_attempt_and_keeps_the_claim(
    db_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.embedder.error = ClassifierError("artifact unavailable")
    ticket = billing_ticket(make_ticket)

    with pytest.raises(pipeline.TransientPipelineError) as raised:
        pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    assert raised.value.attempt == 1
    db_session.refresh(ticket)
    assert ticket.status == "processing"
    assert "triaged" not in event_types(db_session, ticket.id)

    assert triage.release_claim(db_session, ticket.id) is True
    db_session.refresh(ticket)
    assert ticket.status == "pending"


def test_permanent_failure_propagates(
    db_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.embedder.error = ValueError("bad input")
    ticket = billing_ticket(make_ticket)

    with pytest.raises(ValueError, match="bad input"):
        pipeline.triage_ticket(db_session, ticket.id, now=NOW)

    db_session.refresh(ticket)
    assert ticket.status == "processing"


def test_task_triages_once(
    task_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    ticket = billing_ticket(make_ticket)

    assert tasks.process_ticket.run(str(ticket.id)) == "triaged"
    assert tasks.process_ticket.run(str(ticket.id)) == "skipped"

    task_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert event_types(task_session, ticket.id).count("triaged") == 1


def test_task_enqueues_the_optional_summary_only_after_triage(
    task_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[UUID] = []
    monkeypatch.setattr(tasks.queue, "enqueue_summarize_ticket", calls.append)
    ticket = billing_ticket(make_ticket)

    assert tasks.process_ticket.run(str(ticket.id)) == "triaged"
    assert tasks.process_ticket.run(str(ticket.id)) == "skipped"

    assert calls == [ticket.id]


def test_task_retries_a_transient_failure_then_succeeds(
    task_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.embedder.error = ClassifierError("temporary model failure")
    ticket = billing_ticket(make_ticket)

    # A direct call surfaces the retry as the original exception and releases
    # the claim so the re-delivered message can claim the ticket again.
    with pytest.raises(pipeline.TransientPipelineError):
        tasks.process_ticket.run(str(ticket.id))

    task_session.refresh(ticket)
    assert ticket.status == "pending"
    assert ticket.attempts == 1

    fakes.embedder.error = None
    assert tasks.process_ticket.run(str(ticket.id)) == "triaged"

    task_session.refresh(ticket)
    assert ticket.status == "triaged"
    assert ticket.attempts == 2
    assert event_types(task_session, ticket.id).count("triaged") == 1


def test_task_fails_after_the_retry_budget_is_spent(
    task_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.embedder.error = ClassifierError("model still broken")
    ticket = billing_ticket(make_ticket)
    ticket.attempts = tasks.settings.max_task_retries - 1
    task_session.flush()

    assert tasks.process_ticket.run(str(ticket.id)) == "failed"

    task_session.refresh(ticket)
    assert ticket.status == "failed"
    assert ticket.attempts == tasks.settings.max_task_retries
    failure = task_session.scalar(select(FailedJob).where(FailedJob.ticket_id == ticket.id))
    assert failure is not None
    assert failure.attempt == tasks.settings.max_task_retries
    assert "ClassifierError" in failure.error
    assert event_types(task_session, ticket.id)[-1] == "failed"


def test_task_marks_a_permanent_failure_failed(
    task_session: Session,
    make_ticket: Callable[..., Any],
    fakes: SimpleNamespace,
) -> None:
    fakes.embedder.error = ValueError("cannot process this ticket")
    ticket = billing_ticket(make_ticket)

    assert tasks.process_ticket.run(str(ticket.id)) == "failed"

    task_session.refresh(ticket)
    assert ticket.status == "failed"
    failure_count = task_session.scalar(
        select(func.count()).select_from(FailedJob).where(FailedJob.ticket_id == ticket.id)
    )
    assert failure_count == 1
    assert event_types(task_session, ticket.id).count("failed") == 1
