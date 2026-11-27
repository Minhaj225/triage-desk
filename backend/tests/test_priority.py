from typing import Any

import pytest
from app.services import priority


def decide(**overrides: Any) -> priority.PriorityDecision:
    signals: dict[str, Any] = {
        "category": "how_to",
        "customer_tier": "free",
        "text": "How do I export a CSV?",
        "surge_count": 1,
    }
    signals.update(overrides)
    return priority.assess(**signals)


def test_no_signals_is_p4_without_reasons() -> None:
    decision = decide()

    assert decision.score == 0
    assert decision.priority == "p4"
    assert decision.reasons == ()


@pytest.mark.parametrize(
    ("tier", "points", "expected"), [("pro", 1, "p4"), ("enterprise", 2, "p3")]
)
def test_customer_tier_points(tier: str, points: int, expected: str) -> None:
    decision = decide(customer_tier=tier)

    assert decision.score == points
    assert decision.priority == expected
    assert decision.reasons == (f"{tier.capitalize()} customer (+{points})",)


def test_critical_keyword_adds_three_points() -> None:
    decision = decide(text="Our checkout is DOWN for every customer")

    assert decision.score == 3
    assert decision.priority == "p3"
    assert decision.reasons == ("Critical keywords 'down' (+3)",)


def test_critical_keyword_is_matched_once_even_when_repeated() -> None:
    decision = decide(text="down, down and down again - outage everywhere")

    assert decision.score == 3
    assert decision.reasons == ("Critical keywords 'down', 'outage' (+3)",)


def test_critical_words_respect_word_boundaries() -> None:
    assert decide(text="Please let me download the report").score == 0
    assert decide(text="I cannot log in to my account").score == 3
    assert decide(text="This looks like a security issue").score == 3


def test_urgency_words_add_one_point() -> None:
    decision = decide(text="This is blocking our launch, please respond ASAP")

    assert decision.score == 1
    assert decision.priority == "p4"
    assert decision.reasons == ("Urgency words 'asap', 'blocking' (+1)",)


@pytest.mark.parametrize(
    ("category", "points"),
    [("outage", 3), ("billing", 1), ("refund", 1), ("account_access", 1), ("bug_report", 0)],
)
def test_category_points(category: str, points: int) -> None:
    decision = decide(category=category)

    assert decision.score == points
    if points:
        assert decision.reasons == (f"Category {category} (+{points})",)
    else:
        assert decision.reasons == ()


@pytest.mark.parametrize(("count", "points"), [(1, 0), (2, 0), (3, 2), (8, 2)])
def test_surge_threshold(count: int, points: int) -> None:
    decision = decide(surge_count=count)

    assert decision.score == points
    if points:
        assert decision.reasons == (
            f"Surge: {count} tickets in the cluster within 60 minutes (+2)",
        )


def test_all_signals_combine() -> None:
    decision = decide(
        category="outage",
        customer_tier="enterprise",
        text="The service is down, this is urgent",
        surge_count=4,
    )

    assert decision.score == 11
    assert decision.priority == "p1"
    assert decision.reasons == (
        "Enterprise customer (+2)",
        "Critical keywords 'down' (+3)",
        "Urgency words 'urgent' (+1)",
        "Category outage (+3)",
        "Surge: 4 tickets in the cluster within 60 minutes (+2)",
    )


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0, "p4"), (1, "p4"), (2, "p3"), (3, "p3"), (4, "p2"), (5, "p2"), (6, "p1"), (99, "p1")],
)
def test_score_to_priority_boundaries(score: int, expected: str) -> None:
    assert priority.score_to_priority(score) == expected


@pytest.mark.parametrize(
    ("overrides", "expected_score", "expected_priority"),
    [
        ({"customer_tier": "pro", "category": "account_access"}, 2, "p3"),
        ({"customer_tier": "enterprise", "category": "billing"}, 3, "p3"),
        ({"customer_tier": "enterprise", "category": "billing", "text": "asap"}, 4, "p2"),
        ({"customer_tier": "enterprise", "category": "outage"}, 5, "p2"),
        ({"category": "outage", "text": "site down"}, 6, "p1"),
    ],
)
def test_score_band_boundaries_through_signals(
    overrides: dict[str, Any], expected_score: int, expected_priority: str
) -> None:
    decision = decide(**overrides)

    assert decision.score == expected_score
    assert decision.priority == expected_priority


def test_extra_reasons_are_kept_without_points() -> None:
    decision = decide(extra_reasons=["Low classification confidence (0.20 < 0.39)"])

    assert decision.score == 0
    assert decision.reasons == ("Low classification confidence (0.20 < 0.39)",)
