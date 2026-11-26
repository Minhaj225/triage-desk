from functools import lru_cache

import redis
from app.config import get_settings


@lru_cache
def get_redis_client() -> redis.Redis:
    """Return the process-wide Redis client (used for rate limits and queues).

    redis-py retries connection errors three times by default, which turns a
    broker outage into a multi-second stall on the ingest hot path. Fail fast
    instead: the limiter fails open and the sweeper recovers pending tickets.
    """
    settings = get_settings()
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
        retry=redis.retry.Retry(redis.backoff.NoBackoff(), 0),
    )


def get_redis() -> redis.Redis:
    """FastAPI dependency returning the shared Redis client."""
    return get_redis_client()
