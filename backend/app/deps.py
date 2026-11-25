from collections.abc import Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.constants import Role
from app.db import get_db
from app.errors import ApiError
from app.models import User
from app.services.tokens import (
    InvalidTokenError,
    TokenExpiredError,
    decode_access_token,
)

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
