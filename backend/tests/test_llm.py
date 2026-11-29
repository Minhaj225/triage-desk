import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from app.models import TicketEvent
from app.services.llm import factory
from app.services.llm.base import LlmCircuitOpen, LlmError, clean_summary
from app.services.llm.breaker import CircuitBreaker, GuardedProvider
from app.services.llm.gemini import GeminiProvider
from app.services.llm.noop import NoopProvider
from app.services.llm.ollama import OllamaProvider
from app.services.summaries import summarize_ticket
from app.workers import tasks
from sqlalchemy import select
from sqlalchemy.orm import Session

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


@dataclass
class FakeProvider:
    result: str | None = "A short summary."
    error: Exception | None = None
    name: str = "fake"
    model: str = "fake-1"
    calls: int = 0

    def summarize(self, _text: str) -> str | None:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result


def _ollama_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"response": "  Two sentences.  \nSecond. "})


def test_noop_provider_never_calls_out() -> None:
    provider = NoopProvider()

    assert provider.summarize("anything") is None
    assert provider.name == "none"


def test_ollama_sends_the_expected_payload_and_cleans_output() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        seen.append(json.loads(request.content))
        return _ollama_response(request)

    provider = OllamaProvider(
        "http://ollama.local:11434/",
        "llama-test",
        transport=httpx.MockTransport(handler),
    )

    summary = provider.summarize("Subject\nBody")

    assert summary == "Two sentences. Second."
    assert seen[0]["model"] == "llama-test"
    assert seen[0]["stream"] is False
    assert "Subject" in seen[0]["prompt"]


def test_ollama_http_errors_become_llm_errors() -> None:
    provider = OllamaProvider(
        "http://ollama.local:11434",
        "llama-test",
        transport=httpx.MockTransport(lambda _request: httpx.Response(500, text="nope")),
    )

    with pytest.raises(LlmError):
        provider.summarize("Subject\nBody")


def test_gemini_parses_candidates_and_sends_the_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "First."}, {"text": "Second."}]}}]
            },
        )

    provider = GeminiProvider(
        "secret-key",
        "gemini-test",
        base_url="https://gemini.test/v1beta/models",
        transport=httpx.MockTransport(handler),
    )

    summary = provider.summarize("Subject\nBody")

    assert summary == "First. Second."
    assert seen[0].headers["x-goog-api-key"] == "secret-key"
    assert seen[0].url.path.endswith("/gemini-test:generateContent")


def test_gemini_without_candidates_returns_none() -> None:
    provider = GeminiProvider(
        "secret-key",
        "gemini-test",
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json={})),
    )

    assert provider.summarize("Subject\nBody") is None


def test_clean_summary_collapses_whitespace_and_bounds_length() -> None:
    assert clean_summary("  a \n b  ") == "a b"
    assert clean_summary("") is None
    assert clean_summary("x" * 1000) is not None
    assert len(clean_summary("x" * 1000) or "") == 800


def test_clean_summary_strips_a_finished_reasoning_trace() -> None:
    value = "<think>internal reasoning</think>\n\nThe customer was charged twice."

    assert clean_summary(value) == "The customer was charged twice."


def test_clean_summary_rejects_an_unfinished_reasoning_trace() -> None:
    assert clean_summary("<think>still thinking and cut off") is None


def test_circuit_breaker_opens_cools_down_and_resets() -> None:
    now = 1000.0
    breaker = CircuitBreaker(failures_before_open=3, cooldown_seconds=300, clock=lambda: now)

    breaker.record_failure()
    breaker.record_failure()
    breaker.check()
    breaker.record_failure()

    assert breaker.is_open
    with pytest.raises(LlmCircuitOpen):
        breaker.check()

    now += 301
    breaker.check()
    assert not breaker.is_open

    breaker.record_failure()
    breaker.record_success()
    assert breaker.failure_count == 0


def test_guarded_provider_trips_on_errors_and_resets_on_success() -> None:
    breaker = CircuitBreaker(failures_before_open=1, cooldown_seconds=300)
    guarded = GuardedProvider(FakeProvider(error=LlmError("down")), breaker)

    with pytest.raises(LlmError):
        guarded.summarize("text")
    assert breaker.is_open

    healthy = GuardedProvider(FakeProvider(), CircuitBreaker(failures_before_open=1))
    assert healthy.summarize("text") == "A short summary."


def test_factory_falls_back_to_noop_when_configuration_is_incomplete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = SimpleNamespace(
        llm_provider="ollama",
        ollama_url="",
        ollama_model="llama-test",
        llm_timeout_seconds=20.0,
        llm_failures_before_open=3,
        llm_cooldown_seconds=300,
    )
    monkeypatch.setattr(factory, "get_settings", lambda: settings)

    assert isinstance(factory.build_provider(), NoopProvider)

    settings.llm_provider = "gemini"
    settings.gemini_api_key = SimpleNamespace(get_secret_value=lambda: "")
    settings.gemini_model = "gemini-test"
    assert isinstance(factory.build_provider(), NoopProvider)


def test_factory_wraps_a_configured_ollama_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(
        llm_provider="ollama",
        ollama_url="http://ollama.local:11434",
        ollama_model="llama-test",
        llm_timeout_seconds=20.0,
        llm_failures_before_open=3,
        llm_cooldown_seconds=300,
    )
    monkeypatch.setattr(factory, "get_settings", lambda: settings)

    provider = factory.build_provider()

    assert isinstance(provider, GuardedProvider)
    assert provider.name == "ollama"


def _ticket(make_ticket: Callable[..., Any]) -> Any:
    return make_ticket(
        status="assigned",
        category="billing",
        priority="p2",
        triaged_at=NOW,
        due_at=NOW,
    )


def test_summary_is_stored_once_with_an_event(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    ticket = _ticket(make_ticket)
    provider = FakeProvider()

    outcome = summarize_ticket(db_session, ticket.id, provider=provider)

    assert outcome == "summarized"
    db_session.refresh(ticket)
    assert ticket.summary == "A short summary."
    event = db_session.scalar(
        select(TicketEvent).where(
            TicketEvent.ticket_id == ticket.id, TicketEvent.type == "summarized"
        )
    )
    assert event is not None
    assert event.payload == {"provider": "fake", "model": "fake-1"}

    again = summarize_ticket(db_session, ticket.id, provider=provider)
    assert again == "exists"
    assert provider.calls == 1


def test_summary_failure_never_changes_the_ticket(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    ticket = _ticket(make_ticket)
    provider = FakeProvider(error=LlmError("provider down"))

    outcome = summarize_ticket(db_session, ticket.id, provider=provider)

    assert outcome == "failed"
    db_session.refresh(ticket)
    assert ticket.summary is None
    assert ticket.status == "assigned"


def test_summary_skips_untriaged_tickets_and_disabled_providers(
    db_session: Session, make_ticket: Callable[..., Any]
) -> None:
    pending = make_ticket(status="pending")

    assert summarize_ticket(db_session, pending.id, provider=FakeProvider()) == "not_triaged"

    triaged = _ticket(make_ticket)
    assert summarize_ticket(db_session, triaged.id, provider=NoopProvider()) == "disabled"


def test_summary_task_uses_the_configured_provider(
    db_session: Session,
    make_ticket: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @contextmanager
    def scope() -> Iterator[Session]:
        yield db_session

    monkeypatch.setattr(tasks, "session_scope", scope)
    monkeypatch.setattr("app.services.summaries.get_provider", lambda: FakeProvider())
    ticket = _ticket(make_ticket)

    assert tasks.summarize_ticket.run(str(ticket.id)) == "summarized"

    db_session.refresh(ticket)
    assert ticket.summary == "A short summary."
