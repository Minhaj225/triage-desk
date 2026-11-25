from datetime import UTC, datetime, timedelta

import pytest
from app.services.tokens import create_access_token, decode_access_token
from fastapi.testclient import TestClient

from tests.conftest import DEFAULT_PASSWORD


def test_login_returns_jwt_for_valid_credentials(client: TestClient, agent_user: object) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": agent_user.email, "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    claims = decode_access_token(body["access_token"])
    assert claims.subject == agent_user.id
    assert claims.role == "agent"


def test_login_is_case_insensitive_for_email(client: TestClient, agent_user: object) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": agent_user.email.upper(), "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "email,password",
    [
        ("agent@example.com", "wrong-password"),
        ("missing@example.com", DEFAULT_PASSWORD),
    ],
)
def test_login_rejects_bad_credentials(
    client: TestClient, agent_user: object, email: str, password: str
) -> None:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_inactive_user_cannot_log_in(client: TestClient, make_user: object) -> None:
    inactive = make_user(email="inactive@example.com", is_active=False)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": inactive.email, "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": DEFAULT_PASSWORD},
        {"email": "agent@example.com", "password": ""},
        {"email": "agent@example.com", "password": DEFAULT_PASSWORD, "extra": True},
    ],
)
def test_login_validation_errors_use_envelope(
    client: TestClient, payload: dict[str, object]
) -> None:
    response = client.post("/api/v1/auth/login", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_me_requires_a_token(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_me_returns_current_user(
    client: TestClient, agent_user: object, auth_headers: object
) -> None:
    response = client.get("/api/v1/auth/me", headers=auth_headers(agent_user.email))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(agent_user.id)
    assert body["email"] == agent_user.email
    assert body["role"] == "agent"
    assert "password_hash" not in body


def test_me_rejects_malformed_token(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_me_rejects_expired_token(client: TestClient, agent_user: object) -> None:
    expired = create_access_token(
        agent_user.id,
        "agent",
        now=datetime.now(UTC) - timedelta(hours=2),
        expires_minutes=60,
    )

    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired.token}"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


def test_token_for_deactivated_user_is_rejected(
    client: TestClient, agent_user: object, auth_headers: object, db_session: object
) -> None:
    headers = auth_headers(agent_user.email)
    agent_user.is_active = False
    db_session.flush()

    response = client.get("/api/v1/auth/me", headers=headers)

    assert response.status_code == 401
