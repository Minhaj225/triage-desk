import hashlib
import hmac
import time
from datetime import UTC, datetime

from app.errors import ApiError

TOLERANCE_SECONDS = 300


def sign_payload(timestamp: str, body: bytes, secret: str) -> str:
    """Return the documented `sha256=<hex>` signature for a webhook body."""
    message = timestamp.encode("utf-8") + b"." + body
    digest = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_payload(
    *,
    timestamp: str | None,
    signature: str | None,
    body: bytes,
    secret: str,
    now: datetime | None = None,
) -> None:
    """Validate replay window and signature, raising ApiError on failure."""
    if not timestamp or not signature:
        raise ApiError(401, "invalid_signature", "Missing webhook signature headers")

    try:
        sent_at = int(timestamp)
    except ValueError as exc:
        raise ApiError(401, "invalid_signature", "Invalid webhook timestamp") from exc

    moment = now or datetime.now(UTC)
    if abs(int(moment.timestamp()) - sent_at) > TOLERANCE_SECONDS:
        raise ApiError(401, "stale_timestamp", "Webhook timestamp outside the allowed window")

    expected = sign_payload(timestamp, body, secret)
    if not hmac.compare_digest(expected, signature):
        raise ApiError(401, "invalid_signature", "Webhook signature does not match")


def current_timestamp() -> str:
    return str(int(time.time()))
