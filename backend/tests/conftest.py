import os
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

import redis

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://triage:triage@localhost:5432/triagedesk_test",
)
DEFAULT_PASSWORD = "correct-horse-battery-staple"

# Must happen before any app module imports settings.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")


def _ensure_database(database_url: str) -> None:
    url = make_url(database_url)
    if not url.database or not url.database.replace("_", "").isalnum():
        raise RuntimeError(f"unsafe test database name: {url.database!r}")

    with psycopg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        dbname="postgres",
        autocommit=True,
    ) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (url.database,)
        ).fetchone()
        if exists is None:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database)))


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def migrated_database(test_database_url: str) -> None:
    _ensure_database(test_database_url)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def engine(migrated_database: None) -> Iterator[Engine]:
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    yield test_engine
    test_engine.dispose()


@pytest.fixture()
def db_session(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def enqueued(monkeypatch: pytest.MonkeyPatch) -> list[UUID]:
    """Record enqueues instead of talking to the broker."""
    from app.workers import queue

    calls: list[UUID] = []

    def fake_enqueue(ticket_id: UUID) -> bool:
        calls.append(ticket_id)
        return True

    monkeypatch.setattr(queue, "enqueue_process_ticket", fake_enqueue)
    return calls


@pytest.fixture()
def redis_client() -> Iterator[redis.Redis]:
    client = redis.Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        client.ping()
    except redis.RedisError:
        client.close()
        pytest.skip(f"Redis is not reachable at {TEST_REDIS_URL}")
    client.flushdb()
    try:
        yield client
    finally:
        client.flushdb()
        client.close()


@pytest.fixture()
def client(db_session: Session) -> Iterator[TestClient]:
    from app.db import get_db
    from app.main import app

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def make_user(
    db_session: Session,
) -> Callable[..., Any]:
    from app.services.passwords import hash_password

    password_hashes: dict[str, str] = {}

    def factory(
        *,
        email: str = "agent@example.com",
        password: str = DEFAULT_PASSWORD,
        role: str = "agent",
        skills: list[str] | None = None,
        display_name: str = "Test User",
        is_active: bool = True,
    ) -> Any:
        from app.models import User as UserModel

        if password not in password_hashes:
            password_hashes[password] = hash_password(password)
        user: UserModel = UserModel(
            email=email.lower(),
            password_hash=password_hashes[password],
            display_name=display_name,
            role=role,
            skills=skills or [],
            is_active=is_active,
        )
        db_session.add(user)
        db_session.flush()
        return user

    return factory


@pytest.fixture()
def admin_user(make_user: Callable[..., Any]) -> Any:
    return make_user(email="admin@example.com", role="admin", display_name="Admin User")


@pytest.fixture()
def agent_user(make_user: Callable[..., Any]) -> Any:
    return make_user(email="agent@example.com", role="agent", display_name="Agent User")


@pytest.fixture()
def login(client: TestClient) -> Callable[..., str]:
    def do_login(email: str, password: str = DEFAULT_PASSWORD) -> str:
        response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, response.text
        return str(response.json()["access_token"])

    return do_login


@pytest.fixture()
def api_key(db_session: Session, admin_user: Any) -> Any:
    from app.services.api_keys import create_api_key

    created, _full_key = create_api_key(db_session, "test key", admin_user)
    return created


@pytest.fixture()
def api_key_headers(admin_user: Any, db_session: Session) -> Callable[[], dict[str, str]]:
    from app.services.api_keys import create_api_key

    def factory() -> dict[str, str]:
        _key, full_key = create_api_key(db_session, "test key", admin_user)
        return {"X-API-Key": full_key}

    return factory


@pytest.fixture()
def make_ticket(db_session: Session) -> Callable[..., Any]:
    from app.models import Ticket

    def factory(
        *,
        subject: str = "Printer will not connect",
        body: str = "It stopped working after the last update.",
        status: str = "pending",
        source: str = "api",
        external_id: str | None = None,
        idempotency_key: str | None = None,
        created_at: datetime | None = None,
        updated_at: datetime | None = None,
        customer_tier: str = "free",
        assignee_id: UUID | None = None,
        duplicate_of_id: UUID | None = None,
        cluster_id: UUID | None = None,
        category: str | None = None,
        category_confidence: float | None = None,
        category_source: str = "model",
        priority: str | None = None,
        embedding: list[float] | None = None,
        due_at: datetime | None = None,
        triaged_at: datetime | None = None,
        sla_breached_at: datetime | None = None,
        model_version: str | None = None,
    ) -> Any:
        ticket = Ticket(
            source=source,
            external_id=external_id,
            idempotency_key=idempotency_key,
            subject=subject,
            body=body,
            requester_email="requester@example.com",
            customer_tier=customer_tier,
            status=status,
            assignee_id=assignee_id,
            duplicate_of_id=duplicate_of_id,
            cluster_id=cluster_id,
            category=category,
            category_confidence=category_confidence,
            category_source=category_source,
            priority=priority,
            embedding=embedding,
            due_at=due_at,
            triaged_at=triaged_at,
            sla_breached_at=sla_breached_at,
            model_version=model_version,
        )
        if created_at is not None:
            ticket.created_at = created_at
        if updated_at is not None:
            ticket.updated_at = updated_at
        db_session.add(ticket)
        db_session.flush()
        return ticket

    return factory


@pytest.fixture()
def auth_headers(login: Callable[..., str]) -> Callable[..., dict[str, str]]:
    def headers(email: str, password: str = DEFAULT_PASSWORD) -> dict[str, str]:
        return {"Authorization": f"Bearer {login(email, password)}"}

    return headers
