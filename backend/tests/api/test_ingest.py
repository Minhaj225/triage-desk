import time
from collections.abc import Callable, Iterator
from uuid import UUID

import pytest
from app.models import Ticket, TicketEvent
from app.services.api_keys import revoke_api_key
from app.services.rate_limit import RateLimitResult
from app.workers import queue
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import redis


def payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "subject": "Charged twice for March invoice",
        "body": "I see two charges on my card for the same invoice. Please refund one.",
        "requester_email": "jane@example.com",
        "customer_tier": "pro",
    }
    body.update(overrides)
    return body


def test_create_ticket_returns_202_and_persists(
    client: TestClient,
    db_session: Session,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
) -> None:
    headers = api_key_headers()
    response = client.post("/api/v1/tickets", json=payload(external_id="ZD-1"), headers=headers)

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "pending"

    ticket = db_session.get(Ticket, UUID(body["id"]))
    assert ticket is not None
    assert ticket.source == "api"
    assert ticket.status == "pending"
    assert ticket.api_key_id is not None
    event_types = db_session.scalars(
        select(TicketEvent.type).where(TicketEvent.ticket_id == ticket.id)
    ).all()
    assert event_types == ["created"]
    assert enqueued == [ticket.id]


def test_missing_api_key_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/tickets", json=payload())
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_invalid_api_key_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/v1/tickets", json=payload(), headers={"X-API-Key": "td_live_bad_bad"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_revoked_api_key_is_rejected(
    client: TestClient, db_session: Session, admin_user: object
) -> None:
    from app.services.api_keys import create_api_key

    key, full_key = create_api_key(db_session, "revoked", admin_user)  # type: ignore[arg-type]
    revoke_api_key(db_session, key.id)

    response = client.post("/api/v1/tickets", json=payload(), headers={"X-API-Key": full_key})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_repeat_external_id_returns_original_200(
    client: TestClient,
    db_session: Session,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
) -> None:
    headers = api_key_headers()
    first = client.post("/api/v1/tickets", json=payload(external_id="ZD-42"), headers=headers)
    second = client.post("/api/v1/tickets", json=payload(external_id="ZD-42"), headers=headers)

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(enqueued) == 1
    event_count = db_session.scalar(
        select(func.count())
        .select_from(TicketEvent)
        .where(TicketEvent.ticket_id == UUID(first.json()["id"]))
    )
    assert event_count == 1


def test_repeat_idempotency_key_returns_original_200(
    client: TestClient, api_key_headers: Callable[[], dict[str, str]], enqueued: list[UUID]
) -> None:
    headers = {**api_key_headers(), "Idempotency-Key": "7f3c-abc"}
    first = client.post("/api/v1/tickets", json=payload(), headers=headers)
    second = client.post("/api/v1/tickets", json=payload(), headers=headers)

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(enqueued) == 1


def test_idempotency_key_is_scoped_to_source(
    client: TestClient, db_session: Session, api_key_headers: Callable[[], dict[str, str]]
) -> None:
    from app.schemas.ticket import TicketCreate
    from app.services.tickets import ingest_ticket

    headers = {**api_key_headers(), "Idempotency-Key": "shared-key"}
    assert client.post("/api/v1/tickets", json=payload(), headers=headers).status_code == 202

    outcome = ingest_ticket(
        db_session,
        TicketCreate.model_validate(payload()),
        source="webhook:generic",
        idempotency_key="shared-key",
        actor="webhook:generic",
    )
    assert outcome.created is True


@pytest.mark.parametrize(
    "bad_payload",
    [
        payload(subject="x" * 201),
        payload(body="x" * 10001),
        payload(requester_email="not-an-email"),
        payload(customer_tier="platinum"),
        payload(unknown_field=True),
        payload(subject=""),
    ],
)
def test_validation_errors_use_the_error_envelope(
    client: TestClient,
    api_key_headers: Callable[[], dict[str, str]],
    bad_payload: dict[str, object],
) -> None:
    response = client.post("/api/v1/tickets", json=bad_payload, headers=api_key_headers())
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"]


def test_idempotency_key_length_is_bounded(
    client: TestClient, api_key_headers: Callable[[], dict[str, str]]
) -> None:
    headers = {**api_key_headers(), "Idempotency-Key": "k" * 201}
    response = client.post("/api/v1/tickets", json=payload(), headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_enqueue_failure_still_returns_202(
    client: TestClient,
    db_session: Session,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(queue, "enqueue_process_ticket", lambda _ticket_id: False)

    response = client.post("/api/v1/tickets", json=payload(), headers=api_key_headers())

    assert response.status_code == 202
    ticket = db_session.get(Ticket, UUID(response.json()["id"]))
    assert ticket is not None
    assert ticket.status == "pending"
    assert enqueued == []


@pytest.fixture()
def limited_api(
    client: TestClient, redis_client: redis.Redis, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    from app.config import get_settings
    from app.main import app
    from app.redis import get_redis

    monkeypatch.setattr(get_settings(), "rate_limit_per_minute", 2)
    app.dependency_overrides[get_redis] = lambda: redis_client
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_redis, None)


def test_rate_limit_returns_429_with_retry_after(
    limited_api: TestClient,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
) -> None:
    headers = api_key_headers()
    responses = [
        limited_api.post(
            "/api/v1/tickets",
            json=payload(external_id=f"RL-{index}"),
            headers=headers,
        )
        for index in range(3)
    ]

    assert [response.status_code for response in responses] == [202, 202, 429]
    limited = responses[-1]
    assert limited.json()["error"]["code"] == "rate_limited"
    assert 1 <= int(limited.headers["Retry-After"]) <= 60


def test_ingest_survives_redis_outage(
    client: TestClient,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.main import app
    from app.redis import get_redis

    broken = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    app.dependency_overrides[get_redis] = lambda: broken
    try:
        response = client.post("/api/v1/tickets", json=payload(), headers=api_key_headers())
    finally:
        app.dependency_overrides.pop(get_redis, None)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"


def test_slow_rate_limiter_fails_open_fast(
    client: TestClient,
    api_key_headers: Callable[[], dict[str, str]],
    enqueued: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stalled Redis lookup must not hold the ingest request open."""

    def slow_limit(*_args: object, **_kwargs: object) -> RateLimitResult:
        time.sleep(0.5)
        return RateLimitResult(allowed=True, limit=120, remaining=120, retry_after=0)

    monkeypatch.setattr("app.deps.check_rate_limit", slow_limit)
    monkeypatch.setattr("app.deps.RATE_LIMIT_TIMEOUT_SECONDS", 0.05)

    started = time.monotonic()
    response = client.post("/api/v1/tickets", json=payload(), headers=api_key_headers())
    elapsed = time.monotonic() - started

    assert response.status_code == 202, response.text
    assert elapsed < 0.4
