from collections import Counter

import pytest
from scripts.seed_demo import DUPLICATE_COUNT, OUTAGE_BURST_SUBJECT, build_tickets


def test_build_tickets_is_deterministic_and_realistic() -> None:
    first = build_tickets(150)
    second = build_tickets(150)

    assert first == second
    assert len(first) == 150
    assert all(1 <= len(ticket.subject) <= 200 for ticket in first)
    assert all(1 <= len(ticket.body) <= 10000 for ticket in first)
    assert {ticket.customer_tier for ticket in first} <= {"free", "pro", "enterprise"}

    unique = Counter((ticket.subject, ticket.body, ticket.customer_tier) for ticket in first)
    assert len(first) - len(unique) >= DUPLICATE_COUNT
    assert sum(1 for ticket in first if ticket.subject == OUTAGE_BURST_SUBJECT) >= 3


def test_build_tickets_rejects_a_batch_too_small_for_the_mix() -> None:
    with pytest.raises(ValueError, match="too small"):
        build_tickets(10)
