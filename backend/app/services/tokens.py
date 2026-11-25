from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.config import get_settings

ALGORITHM = "HS256"


class TokenError(Exception):
    """Base class for access-token failures."""


class TokenExpiredError(TokenError):
    """The token is well formed but past its expiry."""


class InvalidTokenError(TokenError):
    """The token is malformed, unsigned, or has unusable claims."""


@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_in: int


@dataclass(frozen=True)
class TokenClaims:
    subject: UUID
    role: str
    expires_at: datetime


def create_access_token(
    subject: UUID,
    role: str,
    *,
    now: datetime | None = None,
    expires_minutes: int | None = None,
) -> AccessToken:
    settings = get_settings()
    issued_at = now or datetime.now(UTC)
    lifetime_minutes = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    expires_at = issued_at + timedelta(minutes=lifetime_minutes)
    payload = {
        "sub": str(subject),
        "role": role,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)
    return AccessToken(token=token, expires_in=lifetime_minutes * 60)


def decode_access_token(token: str) -> TokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "role", "iat", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("access token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("access token is invalid") from exc

    subject_value = payload.get("sub")
    role_value = payload.get("role")
    expires_value = payload.get("exp")
    try:
        subject = UUID(str(subject_value))
    except (TypeError, ValueError) as exc:
        raise InvalidTokenError("access token has an invalid subject") from exc
    if not isinstance(role_value, str) or not role_value:
        raise InvalidTokenError("access token has an invalid role")
    if not isinstance(expires_value, int):
        raise InvalidTokenError("access token has an invalid expiry")

    return TokenClaims(
        subject=subject,
        role=role_value,
        expires_at=datetime.fromtimestamp(expires_value, tz=UTC),
    )
