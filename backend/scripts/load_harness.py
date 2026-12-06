"""Shared primitives for the Phase 7 load and chaos tests.

The harness uses the real HTTP API and the host-reachable database. It creates
short-lived API keys for a run so the 120 requests/minute/key limiter remains
active; each key receives at most 100 submissions.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import numpy as np
from sqlalchemy import Engine, bindparam, create_engine, text

DEFAULT_DATABASE_URL = "postgresql+psycopg://triage:triage@localhost:5432/triagedesk"
KEYS_PER_RUN = 100

_SUBJECTS = (
    "Cannot log in after a password reset",
    "Invoice charged twice for the March renewal",
    "Dashboard returns a 502 for the whole team",
    "Export CSV still fails with a server error",
    "Need a refund for the cancelled seats",
    "How do I rotate an API key?",
    "Add Slack notifications for new tickets",
    "Question about the data processing agreement",
)


class HarnessError(RuntimeError):
    """Raised when a run cannot produce a valid measurement."""


@dataclass(frozen=True)
class ApiKeyMaterial:
    key_id: str | None
    name: str
    key: str = field(repr=False)


@dataclass(frozen=True)
class Submission:
    index: int
    ticket_id: UUID | None
    latency: float
    status_code: int | None
    error: str | None


@dataclass(frozen=True)
class TicketState:
    ticket_id: UUID
    status: str
    created_at: datetime
    triaged_at: datetime | None

    @property
    def e2e_seconds(self) -> float | None:
        if self.triaged_at is None:
            return None
        return max(0.0, (self.triaged_at - self.created_at).total_seconds())


@dataclass
class KeyPool:
    token: str | None
    keys: list[ApiKeyMaterial]

    def key_for(self, index: int) -> ApiKeyMaterial:
        return self.keys[index % len(self.keys)]

    async def close(self, client: httpx.AsyncClient) -> None:
        if self.token is None:
            return
        headers = {"Authorization": f"Bearer {self.token}"}
        for material in self.keys:
            if material.key_id is None:
                continue
            try:
                await client.delete(f"/api/v1/api-keys/{material.key_id}", headers=headers)
            except httpx.HTTPError:
                # Keys are named with the run id, so an interrupted run is
                # still identifiable and can be revoked manually.
                continue


def make_run_id(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{uuid4().hex[:6]}"


def key_count_for(count: int) -> int:
    if count <= 0:
        raise ValueError("count must be positive")
    return max(1, math.ceil(count / KEYS_PER_RUN))


def build_ticket_payload(run_id: str, index: int) -> dict[str, str]:
    subject = _SUBJECTS[index % len(_SUBJECTS)]
    tier = ("free", "pro", "enterprise")[index % 3]
    return {
        "external_id": f"{run_id}-{index:05d}",
        "subject": f"{subject} ({index})",
        "body": (
            f"Load test ticket {index} for {run_id}. {subject}. "
            "This is generated traffic; no customer data is involved."
        ),
        "requester_email": "loadtest@example.com",
        "customer_tier": tier,
    }


async def admin_login(client: httpx.AsyncClient, email: str, password: str) -> str:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if response.status_code != 200:
        raise HarnessError(f"admin login failed with HTTP {response.status_code}")
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise HarnessError("admin login response did not contain an access token")
    return token


async def acquire_keys(
    client: httpx.AsyncClient,
    *,
    count: int,
    run_id: str,
    admin_email: str,
    admin_password: str,
    fallback_key: str,
) -> KeyPool:
    """Use admin-created keys when possible, otherwise one supplied key."""
    if admin_email and admin_password:
        token = await admin_login(client, admin_email, admin_password)
        headers = {"Authorization": f"Bearer {token}"}
        keys: list[ApiKeyMaterial] = []
        wanted = key_count_for(count)
        for index in range(wanted):
            name = f"loadtest-{run_id}-{index}"
            response = await client.post("/api/v1/api-keys", headers=headers, json={"name": name})
            if response.status_code != 201:
                raise HarnessError(f"could not create API key {index}: HTTP {response.status_code}")
            body = response.json()
            keys.append(ApiKeyMaterial(key_id=str(body["id"]), name=name, key=str(body["key"])))
        return KeyPool(token=token, keys=keys)

    if not fallback_key:
        raise HarnessError(
            "set TRIAGEDESK_ADMIN_EMAIL/TRIAGEDESK_ADMIN_PASSWORD or TRIAGEDESK_API_KEY"
        )
    if count > KEYS_PER_RUN:
        raise HarnessError(
            f"one API key can submit at most {KEYS_PER_RUN} tickets without hitting "
            "the 120/minute limiter; supply admin credentials so the harness can "
            "create a key per 100 tickets"
        )
    return KeyPool(
        token=None,
        keys=[ApiKeyMaterial(key_id=None, name="env", key=fallback_key)],
    )


async def submit_one(
    client: httpx.AsyncClient,
    material: ApiKeyMaterial,
    payload: dict[str, str],
) -> Submission:
    started = time.perf_counter()
    status_code: int | None = None
    error: str | None = None
    ticket_id: UUID | None = None
    try:
        response = await client.post(
            "/api/v1/tickets",
            json=payload,
            headers={"X-API-Key": material.key},
        )
        status_code = response.status_code
        if response.status_code not in {200, 202}:
            error = f"HTTP {response.status_code}: {response.text[:160]}"
        else:
            raw_id = response.json().get("id")
            try:
                ticket_id = UUID(str(raw_id))
            except (TypeError, ValueError):
                error = "response did not contain a valid ticket id"
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {exc}"
    return Submission(
        index=-1,
        ticket_id=ticket_id,
        latency=time.perf_counter() - started,
        status_code=status_code,
        error=error,
    )


async def submit_batch(
    client: httpx.AsyncClient,
    *,
    run_id: str,
    keys: KeyPool,
    count: int,
    concurrency: int,
) -> list[Submission]:
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def one(index: int) -> Submission:
        async with semaphore:
            result = await submit_one(
                client, keys.key_for(index), build_ticket_payload(run_id, index)
            )
            return Submission(
                index=index,
                ticket_id=result.ticket_id,
                latency=result.latency,
                status_code=result.status_code,
                error=result.error,
            )

    return list(await asyncio.gather(*(one(index) for index in range(count))))


def open_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True, pool_size=5)


def fetch_states(engine: Engine, ids: Sequence[UUID]) -> dict[UUID, TicketState]:
    if not ids:
        return {}
    statement = text(
        """
        SELECT id, status, created_at, triaged_at
        FROM tickets
        WHERE id IN :ids
        """
    ).bindparams(bindparam("ids", expanding=True))
    with engine.connect() as connection:
        rows = connection.execute(statement, {"ids": list(ids)}).all()
    return {
        row.id: TicketState(
            ticket_id=row.id,
            status=row.status,
            created_at=row.created_at,
            triaged_at=row.triaged_at,
        )
        for row in rows
    }


def wait_for_states(
    engine: Engine, ids: Sequence[UUID], timeout: float, poll_seconds: float = 0.25
) -> dict[UUID, TicketState]:
    deadline = time.monotonic() + timeout
    states: dict[UUID, TicketState] = {}
    while True:
        states = fetch_states(engine, ids)
        unfinished = [
            ticket_id
            for ticket_id in ids
            if ticket_id not in states
            or states[ticket_id].triaged_at is None
            or states[ticket_id].status in {"pending", "processing"}
        ]
        if not unfinished or time.monotonic() >= deadline:
            return states
        time.sleep(poll_seconds)


def processing_count(engine: Engine, prefix: str) -> int:
    statement = text(
        "SELECT count(*) FROM tickets WHERE external_id LIKE :pattern AND status = 'processing'"
    )
    with engine.connect() as connection:
        value: int = connection.execute(statement, {"pattern": f"{prefix}%"}).scalar_one()
    return int(value)


def status_counts(engine: Engine, ids: Sequence[UUID]) -> dict[str, int]:
    if not ids:
        return {}
    statement = text(
        "SELECT status, count(*) AS total FROM tickets WHERE id IN :ids GROUP BY status"
    ).bindparams(bindparam("ids", expanding=True))
    with engine.connect() as connection:
        rows = connection.execute(statement, {"ids": list(ids)}).all()
    return {str(row.status): int(row.total) for row in rows}


def triaged_event_counts(engine: Engine, ids: Sequence[UUID]) -> dict[UUID, int]:
    if not ids:
        return {}
    statement = text(
        """
        SELECT ticket_id, count(*) AS total
        FROM ticket_events
        WHERE ticket_id IN :ids AND type = 'triaged'
        GROUP BY ticket_id
        """
    ).bindparams(bindparam("ids", expanding=True))
    with engine.connect() as connection:
        rows = connection.execute(statement, {"ids": list(ids)}).all()
    return {row.ticket_id: int(row.total) for row in rows}


def delete_prefix(engine: Engine, prefix: str) -> int:
    statement = text("DELETE FROM tickets WHERE external_id LIKE :pattern")
    with engine.begin() as connection:
        result = connection.execute(statement, {"pattern": f"{prefix}%"})
    return int(result.rowcount or 0)


def latency_stats(values: Sequence[float]) -> dict[str, float]:
    if not values:
        return {"count": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}
    array = np.asarray(values, dtype=float)
    return {
        "count": float(array.size),
        "p50": float(np.percentile(array, 50)),
        "p95": float(np.percentile(array, 95)),
        "p99": float(np.percentile(array, 99)),
        "max": float(array.max()),
    }


def format_seconds(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.1f} ms"
    return f"{seconds:.2f} s"


def status_counter(submissions: Sequence[Submission]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for submission in submissions:
        if submission.status_code is None:
            counter["network_error"] += 1
        else:
            counter[str(submission.status_code)] += 1
    return dict(sorted(counter.items()))


def first_errors(submissions: Sequence[Submission], limit: int = 5) -> list[str]:
    return [
        f"#{submission.index}: {submission.error}" for submission in submissions if submission.error
    ][:limit]


def as_dict(
    *,
    run_id: str,
    label: str,
    workers: str,
    count: int,
    concurrency: int,
    key_count: int,
    submissions: Sequence[Submission],
    states: dict[UUID, TicketState],
    elapsed: float,
) -> dict[str, Any]:
    completed = [
        state.e2e_seconds
        for state in states.values()
        if state.triaged_at is not None and state.e2e_seconds is not None
    ]
    return {
        "run_id": run_id,
        "label": label,
        "workers": workers,
        "count": count,
        "concurrency": concurrency,
        "key_count": key_count,
        "http_statuses": status_counter(submissions),
        "errors": first_errors(submissions),
        "error_count": sum(1 for submission in submissions if submission.error),
        "submitted": sum(1 for submission in submissions if submission.ticket_id),
        "completed": len(completed),
        "ingest": latency_stats([s.latency for s in submissions]),
        "e2e": latency_stats(completed),
        "elapsed_seconds": elapsed,
        "tickets_per_minute": (len(completed) / elapsed * 60) if elapsed else 0.0,
        "statuses": dict(Counter(state.status for state in states.values())),
    }
