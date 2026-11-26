import json
import time
from uuid import UUID

from app.config import get_settings
from app.models import Ticket, TicketEvent
from app.services.webhooks import sign_payload
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def _body(**overrides: object) -> bytes:
    payload: dict[str, object] = {
        "subject": "Webhook ticket",
        "body": "The integration is failing for every request.",
        "requester_email": "hook@example.com",
    }
    payload.update(overrides)
    return json.dumps(payload).encode()


def _headers(body: bytes, timestamp: str | None = None) -> dict[str, str]:
    stamp = timestamp or str(int(time.time()))
    secret = get_settings().webhook_secret.get_secret_value()
    return {"X-Timestamp": stamp, "X-Signature": sign_payload(stamp, body, secret)}


def test_valid_webhook_creates_ticket(
    client: TestClient, db_session: Session, enqueued: list[UUID]
) -> None:
    body = _body(external_id="HOOK-1")
    response = client.post("/api/v1/webhooks/generic", content=body, headers=_headers(body))

    assert response.status_code == 202, response.text
    ticket = db_session.get(Ticket, UUID(response.json()["id"]))
    assert ticket is not None
    assert ticket.source == "webhook:generic"
    assert ticket.status == "pending"
    assert ticket.api_key_id is None
    assert enqueued == [ticket.id]

    actor = db_session.scalar(select(TicketEvent.actor).where(TicketEvent.ticket_id == ticket.id))
    assert actor == "webhook:generic"


def test_repeat_webhook_is_idempotent(client: TestClient, enqueued: list[UUID]) -> None:
    body = _body(external_id="HOOK-2")
    headers = _headers(body)
    first = client.post("/api/v1/webhooks/generic", content=body, headers=headers)
    second = client.post("/api/v1/webhooks/generic", content=body, headers=headers)

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_bad_signature_is_rejected(client: TestClient, db_session: Session) -> None:
    body = _body()
    response = client.post(
        "/api/v1/webhooks/generic",
        content=body,
        headers={"X-Timestamp": str(int(time.time())), "X-Signature": "sha256=deadbeef"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_signature"
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == 0


def test_stale_timestamp_is_rejected(client: TestClient) -> None:
    body = _body()
    stale = str(int(time.time()) - 301)
    response = client.post("/api/v1/webhooks/generic", content=body, headers=_headers(body, stale))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "stale_timestamp"


def test_invalid_payload_returns_validation_error(client: TestClient) -> None:
    body = json.dumps({"subject": "x"}).encode()
    response = client.post("/api/v1/webhooks/generic", content=body, headers=_headers(body))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
