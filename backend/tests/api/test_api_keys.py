from uuid import uuid4

from app.models import User
from app.services.api_keys import (
    generate_api_key,
    hash_api_key,
    parse_key_prefix,
    verify_api_key,
)
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_created_key_is_shown_once_and_listed_by_prefix(
    client: TestClient, admin_user: object, auth_headers: object, db_session: Session
) -> None:
    response = client.post(
        "/api/v1/api-keys",
        headers=auth_headers(admin_user.email),
        json={"name": "zendesk-import"},
    )

    assert response.status_code == 201
    created = response.json()
    full_key = created["key"]
    assert full_key.startswith("td_live_")
    assert len(full_key) == 49
    assert created["key_prefix"] == parse_key_prefix(full_key)
    assert len(created["key_prefix"]) == 8
    assert created["last_used_at"] is None
    assert created["revoked_at"] is None

    listing = client.get("/api/v1/api-keys", headers=auth_headers(admin_user.email))
    assert listing.status_code == 200
    items = listing.json()
    assert len(items) == 1
    assert "key" not in items[0]
    assert items[0]["key_prefix"] == created["key_prefix"]

    stored = db_session.get(User, admin_user.id)
    assert stored is not None
    assert verify_api_key(db_session, full_key) is not None
    assert hash_api_key(full_key) != full_key


def test_revoked_key_no_longer_verifies(
    client: TestClient, admin_user: object, auth_headers: object, db_session: Session
) -> None:
    created = client.post(
        "/api/v1/api-keys",
        headers=auth_headers(admin_user.email),
        json={"name": "to-revoke"},
    ).json()

    response = client.delete(
        f"/api/v1/api-keys/{created['id']}",
        headers=auth_headers(admin_user.email),
    )

    assert response.status_code == 200
    assert response.json()["revoked_at"] is not None
    assert verify_api_key(db_session, created["key"]) is None


def test_verification_updates_last_used_at(
    client: TestClient, admin_user: object, auth_headers: object, db_session: Session
) -> None:
    created = client.post(
        "/api/v1/api-keys",
        headers=auth_headers(admin_user.email),
        json={"name": "touch-me"},
    ).json()

    verified = verify_api_key(db_session, created["key"])
    db_session.refresh(verified)

    assert verified is not None
    assert verified.last_used_at is not None


def test_unknown_and_malformed_keys_do_not_verify(db_session: Session) -> None:
    generated = generate_api_key()

    assert verify_api_key(db_session, generated.full_key) is None
    assert verify_api_key(db_session, "not-a-key") is None
    assert verify_api_key(db_session, "td_live_short_short") is None
    assert parse_key_prefix("not-a-key") is None


def test_revoking_missing_key_returns_not_found(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    response = client.delete(
        f"/api/v1/api-keys/{uuid4()}",
        headers=auth_headers(admin_user.email),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_api_key_listing_starts_empty(
    client: TestClient, admin_user: object, auth_headers: object
) -> None:
    response = client.get("/api/v1/api-keys", headers=auth_headers(admin_user.email))

    assert response.status_code == 200
    assert response.json() == []
