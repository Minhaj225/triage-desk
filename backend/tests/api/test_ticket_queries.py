from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from app.models import TicketEvent
from app.models.ticket import EMBEDDING_DIMENSIONS
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import redis

BASE = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def vector(*values: float) -> list[float]:
    return [*values, *([0.0] * (EMBEDDING_DIMENSIONS - len(values)))]


def auth(auth_headers: Callable[..., dict[str, str]], email: str) -> dict[str, str]:
    return auth_headers(email)


def test_ticket_reads_require_auth(client: TestClient, make_ticket: Callable[..., Any]) -> None:
    ticket = make_ticket()

    for path in (
        "/api/v1/tickets",
        f"/api/v1/tickets/{ticket.id}",
        f"/api/v1/tickets/{ticket.id}/events",
        f"/api/v1/tickets/{ticket.id}/similar",
    ):
        response = client.get(path)
        assert response.status_code == 401, path


def test_list_is_newest_first_and_cursor_paginated(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    first = make_ticket(subject="First", created_at=BASE)
    second = make_ticket(subject="Second", created_at=BASE + timedelta(minutes=1))
    third = make_ticket(subject="Third", created_at=BASE + timedelta(minutes=2))

    page_one = client.get(
        "/api/v1/tickets", params={"limit": 2}, headers=auth(auth_headers, agent_user.email)
    )
    assert page_one.status_code == 200, page_one.text
    body = page_one.json()
    assert [item["id"] for item in body["items"]] == [str(third.id), str(second.id)]
    assert body["next_cursor"]

    page_two = client.get(
        "/api/v1/tickets",
        params={"limit": 2, "cursor": body["next_cursor"]},
        headers=auth(auth_headers, agent_user.email),
    )
    assert page_two.status_code == 200, page_two.text
    second_body = page_two.json()
    assert [item["id"] for item in second_body["items"]] == [str(first.id)]
    assert second_body["next_cursor"] is None


def test_list_breaks_created_at_ties_by_id(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    tickets = [make_ticket(subject=f"Tie {index}", created_at=BASE) for index in range(3)]

    first_page = client.get(
        "/api/v1/tickets", params={"limit": 2}, headers=auth(auth_headers, agent_user.email)
    ).json()
    second_page = client.get(
        "/api/v1/tickets",
        params={"limit": 2, "cursor": first_page["next_cursor"]},
        headers=auth(auth_headers, agent_user.email),
    ).json()

    seen = [item["id"] for item in first_page["items"] + second_page["items"]]
    assert len(seen) == len(set(seen)) == 3
    assert set(seen) == {str(ticket.id) for ticket in tickets}


def test_list_filters(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    make_ticket(
        subject="Charged TWICE for March", status="assigned", priority="p1", category="billing"
    )
    make_ticket(
        subject="How do I invite someone?", status="triaged", priority="p4", category="how_to"
    )
    headers = auth(auth_headers, agent_user.email)

    by_status = client.get("/api/v1/tickets", params={"status": "assigned"}, headers=headers).json()
    by_priority = client.get("/api/v1/tickets", params={"priority": "p4"}, headers=headers).json()
    by_category = client.get(
        "/api/v1/tickets", params={"category": "billing"}, headers=headers
    ).json()
    by_query = client.get("/api/v1/tickets", params={"q": "charged twice"}, headers=headers).json()

    assert [item["subject"] for item in by_status["items"]] == ["Charged TWICE for March"]
    assert [item["subject"] for item in by_priority["items"]] == ["How do I invite someone?"]
    assert [item["subject"] for item in by_category["items"]] == ["Charged TWICE for March"]
    assert [item["subject"] for item in by_query["items"]] == ["Charged TWICE for March"]


def test_list_rejects_unknown_category_and_bad_cursor(
    client: TestClient,
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    headers = auth(auth_headers, agent_user.email)

    bad_category = client.get("/api/v1/tickets", params={"category": "sales"}, headers=headers)
    bad_cursor = client.get("/api/v1/tickets", params={"cursor": "!!!"}, headers=headers)

    assert bad_category.status_code == 422
    assert bad_category.json()["error"]["code"] == "validation_error"
    assert bad_cursor.status_code == 400
    assert bad_cursor.json()["error"]["code"] == "invalid_cursor"


def test_detail_and_unknown_ticket(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    ticket = make_ticket(subject="Printer offline", category="bug_report", priority="p3")
    headers = auth(auth_headers, agent_user.email)

    response = client.get(f"/api/v1/tickets/{ticket.id}", headers=headers)
    missing = client.get(f"/api/v1/tickets/{uuid4()}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["subject"] == "Printer offline"
    assert body["body"] == "It stopped working after the last update."
    assert body["category"] == "bug_report"
    assert missing.status_code == 404


def test_events_are_returned_in_order(
    client: TestClient,
    db_session: Session,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    ticket = make_ticket()
    db_session.add_all(
        [
            TicketEvent(ticket_id=ticket.id, type="created", payload={}, actor="system"),
            TicketEvent(
                ticket_id=ticket.id, type="triaged", payload={"category": "billing"}, actor="system"
            ),
        ]
    )
    db_session.flush()

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/events", headers=auth(auth_headers, agent_user.email)
    )

    assert response.status_code == 200
    assert [event["type"] for event in response.json()] == ["created", "triaged"]
    assert response.json()[1]["payload"] == {"category": "billing"}


def test_similar_tickets_are_scored_and_exclude_self(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    target = make_ticket(subject="Target", embedding=vector(1.0), status="triaged")
    same = make_ticket(subject="Same", embedding=vector(1.0), status="triaged")
    other = make_ticket(subject="Other", embedding=vector(0.0, 1.0), status="triaged")
    headers = auth(auth_headers, agent_user.email)

    response = client.get(f"/api/v1/tickets/{target.id}/similar", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body] == [str(same.id), str(other.id)]
    assert body[0]["similarity"] == pytest.approx(1.0)
    assert body[1]["similarity"] == pytest.approx(0.0)
    assert target.id not in {item["id"] for item in body}


def test_similar_requires_an_embedding(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    ticket = make_ticket()

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/similar", headers=auth(auth_headers, agent_user.email)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ticket_not_embedded"


def test_patch_status_writes_an_event(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    ticket = make_ticket(status="triaged")
    headers = auth(auth_headers, agent_user.email)

    response = client.patch(
        f"/api/v1/tickets/{ticket.id}", json={"status": "in_progress"}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "in_progress"
    timeline = client.get(f"/api/v1/tickets/{ticket.id}/events", headers=headers).json()
    assert timeline[-1]["type"] == "status_changed"
    assert timeline[-1]["payload"] == {"from": "triaged", "to": "in_progress"}


def test_patch_rejects_invalid_transitions_and_shapes(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    pending = make_ticket(status="pending")
    failed = make_ticket(status="failed")
    headers = auth(auth_headers, agent_user.email)

    invalid = client.patch(
        f"/api/v1/tickets/{pending.id}", json={"status": "in_progress"}, headers=headers
    )
    retry_path = client.patch(
        f"/api/v1/tickets/{failed.id}", json={"status": "pending"}, headers=headers
    )
    empty = client.patch(f"/api/v1/tickets/{pending.id}", json={}, headers=headers)
    null_status = client.patch(
        f"/api/v1/tickets/{pending.id}", json={"status": None}, headers=headers
    )
    unknown_category = client.patch(
        f"/api/v1/tickets/{pending.id}", json={"category": "sales"}, headers=headers
    )

    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "invalid_transition"
    assert retry_path.status_code == 409
    assert retry_path.json()["error"]["code"] == "invalid_transition"
    assert empty.status_code == 422
    assert null_status.status_code == 422
    assert unknown_category.status_code == 422


def test_patch_overrides_category_and_priority(
    client: TestClient,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    triaged_at = BASE
    ticket = make_ticket(
        status="assigned",
        category="billing",
        priority="p3",
        category_confidence=0.72,
        category_source="model",
        triaged_at=triaged_at,
        due_at=triaged_at + timedelta(hours=24),
        model_version="test-v1",
    )
    headers = auth(auth_headers, agent_user.email)

    response = client.patch(
        f"/api/v1/tickets/{ticket.id}",
        json={"category": "refund", "priority": "p1"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["category"] == "refund"
    assert body["category_source"] == "agent"
    assert body["priority"] == "p1"
    due_at = datetime.fromisoformat(body["due_at"].replace("Z", "+00:00"))
    assert due_at == triaged_at + timedelta(minutes=60)

    timeline = client.get(f"/api/v1/tickets/{ticket.id}/events", headers=headers).json()
    by_type = {event["type"]: event for event in timeline}
    assert by_type["category_overridden"]["payload"] == {
        "from": "billing",
        "to": "refund",
        "confidence": pytest.approx(0.72),
    }
    assert by_type["priority_overridden"]["payload"]["to"] == "p1"


def test_patch_reassigns_and_validates_the_assignee(
    client: TestClient,
    make_ticket: Callable[..., Any],
    make_user: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
) -> None:
    inactive = make_user(email="inactive@example.com", is_active=False, skills=["billing"])
    ticket = make_ticket(status="triaged")
    headers = auth(auth_headers, agent_user.email)

    assigned = client.patch(
        f"/api/v1/tickets/{ticket.id}",
        json={"assignee_id": str(agent_user.id)},
        headers=headers,
    )
    invalid = client.patch(
        f"/api/v1/tickets/{ticket.id}", json={"assignee_id": str(uuid4())}, headers=headers
    )
    deactivated = client.patch(
        f"/api/v1/tickets/{ticket.id}", json={"assignee_id": str(inactive.id)}, headers=headers
    )
    unassigned = client.patch(
        f"/api/v1/tickets/{ticket.id}", json={"assignee_id": None}, headers=headers
    )

    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["assignee"]["id"] == str(agent_user.id)
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_assignee"
    assert deactivated.status_code == 422
    assert unassigned.status_code == 200
    assert unassigned.json()["assignee"] is None


def test_retry_requeues_a_failed_ticket_for_admins(
    client: TestClient,
    make_ticket: Callable[..., Any],
    admin_user: Any,
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
    enqueued: list[Any],
) -> None:
    failed = make_ticket(status="failed")
    healthy = make_ticket(status="triaged")
    headers = auth(auth_headers, admin_user.email)

    response = client.post(f"/api/v1/tickets/{failed.id}/retry", headers=headers)
    not_failed = client.post(f"/api/v1/tickets/{healthy.id}/retry", headers=headers)
    forbidden = client.post(
        f"/api/v1/tickets/{healthy.id}/retry", headers=auth(auth_headers, agent_user.email)
    )

    assert response.status_code == 202, response.text
    assert response.json()["status"] == "pending"
    assert failed.id in enqueued
    assert not_failed.status_code == 409
    assert not_failed.json()["error"]["code"] == "not_retryable"
    assert forbidden.status_code == 403

    detail = client.get(f"/api/v1/tickets/{failed.id}", headers=headers).json()
    assert detail["status"] == "pending"
    assert detail["attempts"] == 0


@pytest.fixture()
def metrics_redis(client: TestClient, redis_client: redis.Redis) -> Iterator[redis.Redis]:
    from app.main import app
    from app.redis import get_redis

    app.dependency_overrides[get_redis] = lambda: redis_client
    try:
        yield redis_client
    finally:
        app.dependency_overrides.pop(get_redis, None)


def test_metrics_summary_matches_the_database(
    client: TestClient,
    db_session: Session,
    make_ticket: Callable[..., Any],
    agent_user: Any,
    auth_headers: Callable[..., dict[str, str]],
    metrics_redis: redis.Redis,
) -> None:
    duplicate_source = make_ticket(
        status="triaged",
        category="billing",
        priority="p2",
        embedding=vector(1.0),
        created_at=BASE,
        triaged_at=BASE + timedelta(seconds=10),
    )
    make_ticket(
        status="assigned",
        category="outage",
        priority="p1",
        duplicate_of_id=duplicate_source.id,
        created_at=BASE,
        triaged_at=BASE + timedelta(seconds=20),
        sla_breached_at=BASE,
    )
    make_ticket(status="pending")
    make_ticket(status="resolved", priority="p1")
    metrics_redis.rpush("triage", "one", "two")

    response = client.get("/api/v1/metrics/summary", headers=auth(auth_headers, agent_user.email))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_tickets"] == 4
    assert body["open_tickets"] == 3
    assert body["p1_open"] == 1
    assert body["by_status"]["pending"] == 1
    assert body["by_status"]["triaged"] == 1
    assert body["by_status"]["assigned"] == 1
    assert body["by_status"]["failed"] == 0
    assert body["by_status"]["resolved"] == 1
    assert body["by_priority"]["p1"] == 2
    assert body["by_priority"]["p2"] == 1
    assert body["by_category"]["billing"] == 1
    assert body["by_category"]["outage"] == 1
    assert body["duplicate_rate"] == 0.5
    assert body["queue_depth"] == 2
    assert body["sla_breaches"] == 1
    assert body["triage_latency"]["p50_ms"] == pytest.approx(15000.0, abs=1.0)
    assert body["triage_latency"]["p95_ms"] == pytest.approx(19500.0, abs=1.0)
    assert len(body["tickets_per_hour"]) == 24


def test_metrics_summary_requires_auth(client: TestClient) -> None:
    assert client.get("/api/v1/metrics/summary").status_code == 401


def test_prometheus_endpoint_exposes_custom_series(client: TestClient) -> None:
    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "triagedesk_sla_breaches_total" in response.text


def test_readyz_reports_dependencies(client: TestClient, metrics_redis: redis.Redis) -> None:
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_readyz_reports_redis_failure(client: TestClient) -> None:
    from app.main import app
    from app.redis import get_redis

    broken = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.1)
    app.dependency_overrides[get_redis] = lambda: broken
    try:
        response = client.get("/readyz")
    finally:
        app.dependency_overrides.pop(get_redis, None)

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["redis"] == "error"
    assert response.json()["checks"]["database"] == "ok"
