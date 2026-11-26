import asyncio
from collections.abc import Callable
from functools import partial
from typing import Annotated

import anyio
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

import redis
from app.config import get_settings
from app.constants import Role
from app.db import get_db
from app.errors import ApiError
from app.logging import get_logger
from app.models import ApiKey, User
from app.redis import get_redis
from app.services import api_keys as api_key_service
from app.services.rate_limit import RateLimitResult, check_rate_limit
from app.services.tokens import (
    InvalidTokenError,
    TokenExpiredError,
    decode_access_token,
)

logger = get_logger("deps")

# A stalled broker (including a slow DNS lookup) must not hold ingest open.
RATE_LIMIT_TIMEOUT_SECONDS = 0.5
bearer_scheme = HTTPBearer(auto_error=False, scheme_name="JWT")

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(
            401,
            "unauthorized",
            "Authentication required",
            headers=_UNAUTHORIZED_HEADERS,
        )
    try:
        claims = decode_access_token(credentials.credentials)
    except TokenExpiredError as exc:
        raise ApiError(
            401, "token_expired", "Access token has expired", headers=_UNAUTHORIZED_HEADERS
        ) from exc
    except InvalidTokenError as exc:
        raise ApiError(
            401, "invalid_token", "Invalid access token", headers=_UNAUTHORIZED_HEADERS
        ) from exc

    user = db.get(User, claims.subject)
    if user is None or not user.is_active:
        raise ApiError(401, "invalid_token", "Invalid access token", headers=_UNAUTHORIZED_HEADERS)
    return user


def require_role(*allowed: Role) -> Callable[..., User]:
    def dependency(
        user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if user.role not in allowed:
            raise ApiError(403, "forbidden", "Insufficient permissions")
        return user

    return dependency


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_role("admin"))]
DatabaseSession = Annotated[Session, Depends(get_db)]


def get_api_key(
    db: DatabaseSession,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> ApiKey:
    if not x_api_key:
        raise ApiError(401, "unauthorized", "X-API-Key header required")
    api_key = api_key_service.verify_api_key(db, x_api_key)
    if api_key is None:
        raise ApiError(401, "invalid_api_key", "Invalid or revoked API key")
    return api_key


async def rate_limited_api_key(
    api_key: Annotated[ApiKey, Depends(get_api_key)],
    redis_client: Annotated[redis.Redis, Depends(get_redis)],
) -> ApiKey:
    limit = get_settings().rate_limit_per_minute
    try:
        async with asyncio.timeout(RATE_LIMIT_TIMEOUT_SECONDS):
            result = await anyio.to_thread.run_sync(
                partial(check_rate_limit, redis_client, str(api_key.id), limit=limit),
                abandon_on_cancel=True,
            )
    except TimeoutError:
        # Fail open, exactly like an unreachable Redis: ingest availability wins.
        logger.warning("rate_limit_timeout", api_key_id=str(api_key.id))
        result = RateLimitResult(allowed=True, limit=limit, remaining=limit, retry_after=0)

    if not result.allowed:
        raise ApiError(
            429,
            "rate_limited",
            "Rate limit exceeded",
            details=[{"limit": result.limit, "window_seconds": 60}],
            headers={"Retry-After": str(result.retry_after)},
        )
    return api_key


ApiKeyAuth = Annotated[ApiKey, Depends(rate_limited_api_key)]
