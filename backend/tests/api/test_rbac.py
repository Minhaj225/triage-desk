from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

ADMIN_CALLS: list[tuple[str, str, dict[str, object] | None]] = [
    ("get", "/api/v1/users", None),
    (
        "post",
        "/api/v1/users",
        {
            "email": "new@example.com",
            "password": "a-sufficiently-long-password",
            "display_name": "New User",
        },
    ),
    ("patch", f"/api/v1/users/{uuid4()}", {}),
    ("get", "/api/v1/api-keys", None),
    ("post", "/api/v1/api-keys", {"name": "integration"}),
    ("delete", f"/api/v1/api-keys/{uuid4()}", None),
]


@pytest.mark.parametrize("method,path,body", ADMIN_CALLS)
def test_anonymous_is_unauthorized(
    client: TestClient, method: str, path: str, body: dict[str, object] | None
) -> None:
    response = client.request(method, path, json=body)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize("method,path,body", ADMIN_CALLS)
def test_agent_is_forbidden(
    client: TestClient,
    agent_user: object,
    auth_headers: object,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    response = client.request(method, path, json=body, headers=auth_headers(agent_user.email))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_admin_can_list_users_and_keys(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    headers = auth_headers(admin_user.email)

    users = client.get("/api/v1/users", headers=headers)
    keys = client.get("/api/v1/api-keys", headers=headers)

    assert users.status_code == 200
    assert keys.status_code == 200
    assert [user["email"] for user in users.json()] == [admin_user.email]


def test_agent_can_use_own_profile(
    client: TestClient, agent_user: object, auth_headers: object
) -> None:
    response = client.get("/api/v1/auth/me", headers=auth_headers(agent_user.email))

    assert response.status_code == 200
