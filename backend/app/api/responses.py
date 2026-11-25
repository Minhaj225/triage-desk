from typing import Any

from app.schemas.errors import ErrorResponse

UNAUTHORIZED_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {
        "model": ErrorResponse,
        "description": "Missing, invalid or expired access token",
    }
}

ADMIN_RESPONSES: dict[int | str, dict[str, Any]] = {
    **UNAUTHORIZED_RESPONSES,
    403: {"model": ErrorResponse, "description": "Admin role required"},
}
