from uuid import uuid4

from app.workers import queue
from kombu.exceptions import OperationalError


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
