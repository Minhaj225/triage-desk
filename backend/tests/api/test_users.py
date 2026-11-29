from uuid import uuid4

from app.models import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import DEFAULT_PASSWORD


def test_agent_lists_only_active_assignable_users_without_contact_details(
    client: TestClient,
    make_user: object,
    agent_user: object,
    admin_user: object,
    auth_headers: object,
) -> None:
    make_user(email="inactive@example.com", display_name="Inactive", is_active=False)

    response = client.get("/api/v1/users/assignable", headers=auth_headers(agent_user.email))

    assert response.status_code == 200, response.text
    body = response.json()
    names = {item["display_name"] for item in body}
    assert names == {"Agent User", "Admin User"}
    assert all("email" not in item for item in body)
    assert {item["role"] for item in body} == {"agent", "admin"}


def test_assignable_users_require_auth(client: TestClient) -> None:
    assert client.get("/api/v1/users/assignable").status_code == 401


def test_admin_creates_user_with_normalised_fields(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    response = client.post(
        "/api/v1/users",
        headers=auth_headers(admin_user.email),
        json={
            "email": "New.Agent@Example.COM",
            "password": "a-sufficiently-long-password",
            "display_name": "New Agent",
            "role": "agent",
            "skills": ["Billing", "billing", " Refund "],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.agent@example.com"
    assert body["role"] == "agent"
    assert body["skills"] == ["billing", "refund"]
    assert body["is_active"] is True
    assert "password" not in body
    assert "password_hash" not in body


def test_new_user_can_log_in(client: TestClient, admin_user: object, auth_headers: object) -> None:
    client.post(
        "/api/v1/users",
        headers=auth_headers(admin_user.email),
        json={
            "email": "created@example.com",
            "password": "a-sufficiently-long-password",
            "display_name": "Created",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "created@example.com", "password": "a-sufficiently-long-password"},
    )

    assert response.status_code == 200


def test_duplicate_email_returns_conflict(
    client: TestClient, admin_user: object, auth_headers: object, agent_user: object
) -> None:
    response = client.post(
        "/api/v1/users",
        headers=auth_headers(admin_user.email),
        json={
            "email": agent_user.email.upper(),
            "password": "a-sufficiently-long-password",
            "display_name": "Duplicate",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_short_password_is_rejected(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    response = client.post(
        "/api/v1/users",
        headers=auth_headers(admin_user.email),
        json={"email": "short@example.com", "password": "short", "display_name": "Short"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_admin_updates_role_skills_and_active_flag(
    client: TestClient,
    admin_user: object,
    agent_user: object,
    auth_headers: object,
    db_session: Session,
) -> None:
    response = client.patch(
        f"/api/v1/users/{agent_user.id}",
        headers=auth_headers(admin_user.email),
        json={
            "display_name": "Promoted",
            "role": "admin",
            "skills": ["Outage", "outage", "Billing"],
            "is_active": False,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["display_name"] == "Promoted"
    assert body["role"] == "admin"
    assert body["skills"] == ["outage", "billing"]
    assert body["is_active"] is False

    db_session.refresh(agent_user)
    assert agent_user.role == "admin"


def test_deactivated_user_cannot_log_in(
    client: TestClient,
    admin_user: object,
    agent_user: object,
    auth_headers: object,
) -> None:
    client.patch(
        f"/api/v1/users/{agent_user.id}",
        headers=auth_headers(admin_user.email),
        json={"is_active": False},
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": agent_user.email, "password": DEFAULT_PASSWORD},
    )

    assert response.status_code == 401


def test_admin_resets_password(
    client: TestClient,
    admin_user: object,
    agent_user: object,
    auth_headers: object,
) -> None:
    response = client.patch(
        f"/api/v1/users/{agent_user.id}",
        headers=auth_headers(admin_user.email),
        json={"password": "brand-new-long-password"},
    )

    assert response.status_code == 200
    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": agent_user.email, "password": DEFAULT_PASSWORD},
    )
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": agent_user.email, "password": "brand-new-long-password"},
    )

    assert old_login.status_code == 401
    assert new_login.status_code == 200


def test_null_update_fields_do_not_clear_data(
    client: TestClient,
    admin_user: object,
    agent_user: object,
    auth_headers: object,
) -> None:
    response = client.patch(
        f"/api/v1/users/{agent_user.id}",
        headers=auth_headers(admin_user.email),
        json={
            "display_name": None,
            "role": None,
            "skills": None,
            "is_active": None,
        },
    )

    assert response.status_code == 200
    assert response.json()["display_name"] == agent_user.display_name
    assert response.json()["role"] == "agent"
    assert response.json()["is_active"] is True


def test_update_missing_user_returns_not_found(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    response = client.patch(
        f"/api/v1/users/{uuid4()}",
        headers=auth_headers(admin_user.email),
        json={"display_name": "Ghost"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_stored_password_is_hashed(
    client: TestClient,
    admin_user: object,
    auth_headers: object,
    db_session: Session,
) -> None:
    client.post(
        "/api/v1/users",
        headers=auth_headers(admin_user.email),
        json={
            "email": "hashed@example.com",
            "password": "a-sufficiently-long-password",
            "display_name": "Hashed",
        },
    )

    user = db_session.query(User).filter_by(email="hashed@example.com").one()
    assert user.password_hash.startswith("$argon2")
    assert user.password_hash != "a-sufficiently-long-password"
