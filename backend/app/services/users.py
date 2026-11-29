from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import User
from app.schemas.user import UserCreate, UserUpdate
from app.services.passwords import (
    hash_password,
    verify_against_dummy,
    verify_password,
)


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_against_dummy(password)
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return user


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at, User.email)).all())


def list_assignable_users(db: Session) -> list[User]:
    """Active agents/admins, without contact details, for filters and reassignment."""
    return list(
        db.scalars(
            select(User)
            .where(User.is_active.is_(True))
            .order_by(User.display_name, User.created_at)
        ).all()
    )


def get_user(db: Session, user_id: UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(404, "not_found", "User not found")
    return user


def create_user(db: Session, payload: UserCreate) -> User:
    existing = db.scalar(select(User.id).where(User.email == payload.email))
    if existing is not None:
        raise ApiError(409, "email_taken", "A user with this email already exists")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role=payload.role,
        skills=payload.skills,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "email_taken", "A user with this email already exists") from exc
    db.refresh(user)
    return user


def update_user(db: Session, user_id: UUID, payload: UserUpdate) -> User:
    user = get_user(db, user_id)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    password = changes.pop("password", None)
    for field, value in changes.items():
        setattr(user, field, value)
    if password is not None:
        user.password_hash = hash_password(password)
    db.commit()
    db.refresh(user)
    return user
