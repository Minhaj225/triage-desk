from datetime import UTC, datetime

from app.services.rate_limit import check_rate_limit

import redis

NOW = datetime(2026, 11, 25, 12, 0, 30, tzinfo=UTC)


def test_allows_requests_up_to_the_limit(redis_client: redis.Redis) -> None:
    first = check_rate_limit(redis_client, "key-a", limit=2, now=NOW)
    second = check_rate_limit(redis_client, "key-a", limit=2, now=NOW)

    assert first.allowed is True
    assert first.remaining == 1
    assert second.allowed is True
    assert second.remaining == 0


def test_blocks_above_the_limit_with_retry_after(redis_client: redis.Redis) -> None:
    check_rate_limit(redis_client, "key-b", limit=1, now=NOW)
    blocked = check_rate_limit(redis_client, "key-b", limit=1, now=NOW)

    assert blocked.allowed is False
    assert blocked.retry_after == 30


def test_identifiers_have_separate_buckets(redis_client: redis.Redis) -> None:
    check_rate_limit(redis_client, "key-c", limit=1, now=NOW)
    other = check_rate_limit(redis_client, "key-d", limit=1, now=NOW)
    assert other.allowed is True


def test_a_new_window_resets_the_counter(redis_client: redis.Redis) -> None:
    check_rate_limit(redis_client, "key-e", limit=1, now=NOW)
    later = check_rate_limit(redis_client, "key-e", limit=1, now=NOW.replace(minute=1))
    assert later.allowed is True


def test_redis_errors_fail_open() -> None:
    broken = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    result = check_rate_limit(broken, "key-f", limit=1, now=NOW)
    assert result.allowed is True
    assert result.retry_after == 0
