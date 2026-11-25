from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from app.config import get_settings
from app.services.tokens import (
    InvalidTokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
)


def test_round_trip_claims() -> None:
    user_id = uuid4()

    token = create_access_token(user_id, "admin")

    claims = decode_access_token(token.token)
    assert claims.subject == user_id
    assert claims.role == "admin"
    assert claims.expires_at > datetime.now(UTC)
    assert token.expires_in == get_settings().jwt_expire_minutes * 60


def test_expired_token_is_rejected() -> None:
    now = datetime.now(UTC)
    token = create_access_token(uuid4(), "agent", now=now - timedelta(hours=2), expires_minutes=60)

    with pytest.raises(TokenExpiredError):
        decode_access_token(token.token)


def test_tampered_token_is_rejected() -> None:
    token = create_access_token(uuid4(), "agent").token
    head, payload, signature = token.split(".")
    tampered = f"{head}.{payload}.{signature[:-2]}xx"

    with pytest.raises(InvalidTokenError):
        decode_access_token(tampered)


def test_token_signed_with_another_secret_is_rejected() -> None:
    forged = jwt.encode(
        {
            "sub": str(uuid4()),
            "role": "admin",
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int((datetime.now(UTC) + timedelta(hours=1)).timestamp()),
        },
        "a-different-secret-with-at-least-32-characters",
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_token_missing_claims_is_rejected() -> None:
    settings = get_settings()
    token = jwt.encode(
        {"sub": str(uuid4())},
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_token_with_non_uuid_subject_is_rejected() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": "not-a-uuid",
            "role": "agent",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(token)
