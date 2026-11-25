from uuid import UUID

from fastapi import APIRouter, status

from app.api.responses import ADMIN_RESPONSES
from app.deps import AdminUser, DatabaseSession
from app.models import ApiKey
from app.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from app.schemas.errors import ErrorResponse
from app.services import api_keys as api_key_service

router = APIRouter(prefix="/api-keys", tags=["api-keys"], responses=ADMIN_RESPONSES)


@router.get("", response_model=list[ApiKeyRead], summary="List API keys (prefix only)")
def list_api_keys(db: DatabaseSession, _admin: AdminUser) -> list[ApiKey]:
    return api_key_service.list_api_keys(db)


@router.post(
    "",
    response_model=ApiKeyCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Create an API key; the full key is returned once",
)
def create_api_key(payload: ApiKeyCreate, db: DatabaseSession, admin: AdminUser) -> ApiKeyCreated:
    api_key, full_key = api_key_service.create_api_key(db, payload.name, admin)
    read = ApiKeyRead.model_validate(api_key)
    return ApiKeyCreated(**read.model_dump(), key=full_key)


@router.delete(
    "/{key_id}",
    response_model=ApiKeyRead,
    responses={404: {"model": ErrorResponse, "description": "API key not found"}},
    summary="Revoke an API key",
)
def revoke_api_key(key_id: UUID, db: DatabaseSession, _admin: AdminUser) -> ApiKey:
    return api_key_service.revoke_api_key(db, key_id)
