from uuid import UUID

from fastapi import APIRouter, status

from app.api.responses import ADMIN_RESPONSES, UNAUTHORIZED_RESPONSES
from app.deps import AdminUser, CurrentUser, DatabaseSession
from app.models import User
from app.schemas.errors import ErrorResponse
from app.schemas.user import AssigneeOption, UserCreate, UserRead, UserUpdate
from app.services import users as user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/assignable",
    response_model=list[AssigneeOption],
    responses=UNAUTHORIZED_RESPONSES,
    summary="List active users available for filters and reassignment",
)
def list_assignable_users(db: DatabaseSession, _user: CurrentUser) -> list[User]:
    return user_service.list_assignable_users(db)


@router.get(
    "",
    response_model=list[UserRead],
    responses=ADMIN_RESPONSES,
    summary="List users",
)
def list_users(db: DatabaseSession, _admin: AdminUser) -> list[User]:
    return user_service.list_users(db)


@router.post(
    "",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        **ADMIN_RESPONSES,
        409: {"model": ErrorResponse, "description": "Email already registered"},
    },
    summary="Create an agent or admin",
)
def create_user(payload: UserCreate, db: DatabaseSession, _admin: AdminUser) -> User:
    return user_service.create_user(db, payload)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    responses={
        **ADMIN_RESPONSES,
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    summary="Update role, skills, active flag or password",
)
def update_user(user_id: UUID, payload: UserUpdate, db: DatabaseSession, _admin: AdminUser) -> User:
    return user_service.update_user(db, user_id, payload)
