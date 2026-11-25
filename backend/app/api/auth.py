from fastapi import APIRouter

from app.api.responses import UNAUTHORIZED_RESPONSES
from app.deps import CurrentUser, DatabaseSession
from app.errors import ApiError
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.errors import ErrorResponse
from app.schemas.user import UserRead
from app.services.tokens import create_access_token
from app.services.users import authenticate_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse, "description": "Invalid email or password"}},
    summary="Exchange email and password for a JWT",
)
def login(payload: LoginRequest, db: DatabaseSession) -> TokenResponse:
    user = authenticate_user(db, str(payload.email), payload.password)
    if user is None:
        raise ApiError(
            401,
            "invalid_credentials",
            "Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token.token, expires_in=token.expires_in)


@router.get(
    "/me",
    response_model=UserRead,
    responses=UNAUTHORIZED_RESPONSES,
    summary="Return the authenticated user",
)
def me(user: CurrentUser) -> User:
    return user
