from types import SimpleNamespace
from uuid import uuid4

from app.workers import queue
from kombu.exceptions import OperationalError


def test_killed_tasks_are_redelivered_within_three_minutes() -> None:
    options = queue.celery_app.conf.broker_transport_options

    assert options["visibility_timeout"] == 180
    assert queue.celery_app.conf.task_acks_late is True
    assert queue.celery_app.conf.task_reject_on_worker_lost is True


def test_successful_enqueue_returns_true(monkeypatch: object) -> None:
    calls: list[tuple[str, list[str]]] = []

    def fake_send_task(name: str, args: list[str], retry: bool = True) -> None:
        assert retry is False
        calls.append((name, args))

    monkeypatch.setattr(queue.celery_app, "send_task", fake_send_task)  # type: ignore[attr-defined]
    ticket_id = uuid4()

    assert queue.enqueue_process_ticket(ticket_id) is True
    assert calls == [("app.workers.tasks.process_ticket", [str(ticket_id)])]


def test_broker_outage_is_logged_and_returns_false(monkeypatch: object) -> None:
    def failing_send_task(*_args: object, **_kwargs: object) -> None:
        raise OperationalError("broker down")

    monkeypatch.setattr(queue.celery_app, "send_task", failing_send_task)  # type: ignore[attr-defined]

    assert queue.enqueue_process_ticket(uuid4()) is False


def test_summary_enqueue_is_a_noop_when_llm_is_disabled(monkeypatch: object) -> None:
    monkeypatch.setattr(queue, "get_settings", lambda: SimpleNamespace(llm_provider="none"))

    assert queue.enqueue_summarize_ticket(uuid4()) is False


def test_summary_enqueue_uses_its_own_task(monkeypatch: object) -> None:
    calls: list[tuple[str, list[str]]] = []

    def fake_send_task(name: str, args: list[str], retry: bool = True) -> None:
        assert retry is False
        calls.append((name, args))

    monkeypatch.setattr(queue, "get_settings", lambda: SimpleNamespace(llm_provider="ollama"))
    monkeypatch.setattr(queue.celery_app, "send_task", fake_send_task)  # type: ignore[attr-defined]
    ticket_id = uuid4()

    assert queue.enqueue_summarize_ticket(ticket_id) is True
    assert calls == [("app.workers.tasks.summarize_ticket", [str(ticket_id)])]
