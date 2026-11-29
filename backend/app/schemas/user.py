from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.constants import Role


def _normalise_skills(values: list[str]) -> list[str]:
    normalised: list[str] = []
    for value in values:
        skill = value.strip().lower()
        if not skill:
            raise ValueError("skills must not be blank")
        if len(skill) > 50:
            raise ValueError("each skill must be at most 50 characters")
        if skill not in normalised:
            normalised.append(skill)
    return normalised


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    role: Role = "agent"
    skills: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, value: EmailStr) -> str:
        return str(value).lower()

    @field_validator("skills")
    @classmethod
    def _normalise_user_skills(cls, values: list[str]) -> list[str]:
        return _normalise_skills(values)


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Role | None = None
    skills: list[str] | None = Field(default=None, max_length=20)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)

    @field_validator("skills")
    @classmethod
    def _normalise_user_skills(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _normalise_skills(values)


class AssigneeOption(BaseModel):
    """Minimal active-user shape any signed-in agent may read for filters/reassignment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    role: Role
    skills: list[str]


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str
    role: Role
    skills: list[str]
    is_active: bool
    created_at: datetime
