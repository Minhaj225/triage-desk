import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import ApiKey, User

KEY_PREFIX_LENGTH = 8
KEY_PATTERN = re.compile(r"^td_live_([A-Za-z0-9_-]{8})_([A-Za-z0-9_-]{32})$")
TOUCH_INTERVAL = timedelta(seconds=60)


@dataclass(frozen=True)
class GeneratedApiKey:
    full_key: str
    key_prefix: str
    key_hash: str


def hash_api_key(full_key: str) -> str:
    return hashlib.sha256(full_key.encode("utf-8")).hexdigest()


def parse_key_prefix(full_key: str) -> str | None:
    match = KEY_PATTERN.fullmatch(full_key)
    return match.group(1) if match else None


def generate_api_key() -> GeneratedApiKey:
    prefix = secrets.token_urlsafe(6)[:KEY_PREFIX_LENGTH]
    secret = secrets.token_urlsafe(24)
    full_key = f"td_live_{prefix}_{secret}"
    return GeneratedApiKey(full_key=full_key, key_prefix=prefix, key_hash=hash_api_key(full_key))


def create_api_key(db: Session, name: str, created_by: User) -> tuple[ApiKey, str]:
    generated = generate_api_key()
    api_key = ApiKey(
        name=name,
        key_prefix=generated.key_prefix,
        key_hash=generated.key_hash,
        created_by=created_by.id,
    )
    db.add(api_key)
    db.commit()
    db.refresh(api_key)
    return api_key, generated.full_key


def list_api_keys(db: Session) -> list[ApiKey]:
    return list(db.scalars(select(ApiKey).order_by(ApiKey.created_at.desc(), ApiKey.id)).all())


def revoke_api_key(db: Session, key_id: UUID) -> ApiKey:
    api_key = db.get(ApiKey, key_id)
    if api_key is None:
        raise ApiError(404, "not_found", "API key not found")
    if api_key.revoked_at is None:
        api_key.revoked_at = datetime.now(UTC)
        db.commit()
        db.refresh(api_key)
    return api_key


def verify_api_key(db: Session, full_key: str, *, touch: bool = True) -> ApiKey | None:
    prefix = parse_key_prefix(full_key)
    if prefix is None:
        return None
    digest = hash_api_key(full_key)
    candidates = db.scalars(
        select(ApiKey).where(ApiKey.key_prefix == prefix, ApiKey.revoked_at.is_(None))
    ).all()
    matched: ApiKey | None = None
    for candidate in candidates:
        if hmac.compare_digest(candidate.key_hash, digest):
            matched = candidate
    if matched is None:
        return None

    now = datetime.now(UTC)
    if touch and (matched.last_used_at is None or now - matched.last_used_at > TOUCH_INTERVAL):
        matched.last_used_at = now
        db.flush()
    return matched
