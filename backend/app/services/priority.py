"""Deterministic, explainable priority rules (Part 6.1).

Every weight lives in this module so the rule table can be read (and tuned) in
one place. `assess` never reads configuration or the database: callers pass the
signals, which keeps the engine table-testable.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

CRITICAL_KEYWORDS: Final[tuple[str, ...]] = (
    "down",
    "outage",
    "cannot log in",
    "data loss",
    "security",
    "breach",
    "charged twice",
    "unauthorized",
)
URGENCY_KEYWORDS: Final[tuple[str, ...]] = (
    "urgent",
    "asap",
    "immediately",
    "blocking",
)

CRITICAL_POINTS: Final[int] = 3
URGENCY_POINTS: Final[int] = 1
TIER_POINTS: Final[dict[str, int]] = {"enterprise": 2, "pro": 1, "free": 0}
CATEGORY_POINTS: Final[dict[str, int]] = {
    "outage": 3,
    "billing": 1,
    "refund": 1,
    "account_access": 1,
}
SURGE_POINTS: Final[int] = 2
SURGE_MIN_TICKETS: Final[int] = 3

P1_MIN_SCORE: Final[int] = 6
P2_MIN_SCORE: Final[int] = 4
P3_MIN_SCORE: Final[int] = 2


def _compile(keywords: Iterable[str]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    return tuple(
        (keyword, re.compile(rf"\b{re.escape(keyword)}\b", re.IGNORECASE)) for keyword in keywords
    )


_CRITICAL_PATTERNS = _compile(CRITICAL_KEYWORDS)
_URGENCY_PATTERNS = _compile(URGENCY_KEYWORDS)


@dataclass(frozen=True, slots=True)
class PriorityDecision:
    priority: str
    score: int
    reasons: tuple[str, ...]


def score_to_priority(score: int) -> str:
    """Map the summed score to a priority band (>=6 p1, 4-5 p2, 2-3 p3, else p4)."""
    if score >= P1_MIN_SCORE:
        return "p1"
    if score >= P2_MIN_SCORE:
        return "p2"
    if score >= P3_MIN_SCORE:
        return "p3"
    return "p4"


def matched_keywords(text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> list[str]:
    return [keyword for keyword, pattern in patterns if pattern.search(text)]


def assess(
    *,
    category: str,
    customer_tier: str,
    text: str,
    surge_count: int,
    extra_reasons: Iterable[str] = (),
) -> PriorityDecision:
    """Score one ticket and return the priority with human-readable reasons."""
    score = 0
    reasons: list[str] = list(extra_reasons)

    tier_points = TIER_POINTS.get(customer_tier, 0)
    if tier_points:
        score += tier_points
        reasons.append(f"{customer_tier.capitalize()} customer (+{tier_points})")

    critical = matched_keywords(text, _CRITICAL_PATTERNS)
    if critical:
        score += CRITICAL_POINTS
        listed = ", ".join(f"'{keyword}'" for keyword in critical)
        reasons.append(f"Critical keywords {listed} (+{CRITICAL_POINTS})")

    urgency = matched_keywords(text, _URGENCY_PATTERNS)
    if urgency:
        score += URGENCY_POINTS
        listed = ", ".join(f"'{keyword}'" for keyword in urgency)
        reasons.append(f"Urgency words {listed} (+{URGENCY_POINTS})")

    category_points = CATEGORY_POINTS.get(category, 0)
    if category_points:
        score += category_points
        reasons.append(f"Category {category} (+{category_points})")

    if surge_count >= SURGE_MIN_TICKETS:
        score += SURGE_POINTS
        reasons.append(
            f"Surge: {surge_count} tickets in the cluster within 60 minutes (+{SURGE_POINTS})"
        )

    return PriorityDecision(priority=score_to_priority(score), score=score, reasons=tuple(reasons))
