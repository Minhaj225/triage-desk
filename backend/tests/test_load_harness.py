import pytest
from scripts.load_harness import (
    build_ticket_payload,
    format_seconds,
    key_count_for,
    latency_stats,
)


def test_key_count_keeps_each_key_below_the_rate_limit() -> None:
    assert key_count_for(1) == 1
    assert key_count_for(100) == 1
    assert key_count_for(101) == 2
    assert key_count_for(200) == 2


def test_key_count_rejects_empty_batch() -> None:
    with pytest.raises(ValueError):
        key_count_for(0)


def test_payload_has_unique_external_ids_and_safe_content() -> None:
    first = build_ticket_payload("load-test", 1)
    second = build_ticket_payload("load-test", 2)

    assert first["external_id"] == "load-test-00001"
    assert second["external_id"] == "load-test-00002"
    assert first["external_id"] != second["external_id"]
    assert first["requester_email"] == "loadtest@example.com"
    assert first["customer_tier"] in {"free", "pro", "enterprise"}


def test_latency_stats_are_empty_safe_and_ordered() -> None:
    empty = latency_stats([])
    assert empty["p50"] == 0.0

    stats = latency_stats([1.0, 2.0, 3.0, 4.0, 5.0])
    assert stats["count"] == 5.0
    assert stats["p50"] == 3.0
    assert stats["p50"] <= stats["p95"] <= stats["p99"] <= stats["max"]


def test_format_seconds_switches_units() -> None:
    assert format_seconds(0.0123) == "12.3 ms"
    assert format_seconds(1.234) == "1.23 s"
