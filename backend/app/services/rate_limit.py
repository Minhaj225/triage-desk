from dataclasses import dataclass
from datetime import UTC, datetime

import redis
from app.logging import get_logger

logger = get_logger("services.rate_limit")

WINDOW_SECONDS = 60
KEY_TTL_SECONDS = 70


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int


def check_rate_limit(
    client: redis.Redis,
    identifier: str,
    *,
    limit: int,
    now: datetime | None = None,
) -> RateLimitResult:
    """Fixed-window counter per identifier.

    Redis failures fail open: ingest availability matters more than rate
    limiting while the broker/cache is down. The caller still returns 202.
    """
    moment = now or datetime.now(UTC)
    window = int(moment.timestamp() // WINDOW_SECONDS)
    key = f"rl:{identifier}:{window}"

    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, KEY_TTL_SECONDS)
        count, _ = pipe.execute()
    except redis.exceptions.RedisError as exc:
        logger.warning(
            "rate_limit_unavailable",
            identifier=identifier,
            error_type=type(exc).__name__,
        )
        return RateLimitResult(allowed=True, limit=limit, remaining=limit, retry_after=0)

    used = int(count)
    if used > limit:
        seconds_left = WINDOW_SECONDS - int(moment.timestamp() % WINDOW_SECONDS)
        return RateLimitResult(
            allowed=False,
            limit=limit,
            remaining=0,
            retry_after=max(seconds_left, 1),
        )
    return RateLimitResult(
        allowed=True,
        limit=limit,
        remaining=max(limit - used, 0),
        retry_after=0,
    )
