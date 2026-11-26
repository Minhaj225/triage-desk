"""Canonical ticket categories.

`CATEGORIES` is the single source of truth for the API, the UI and the priority
rules (Phase 4 imports it rather than repeating strings).
"""

from typing import Final

CATEGORIES: Final[tuple[str, ...]] = (
    "billing",
    "account_access",
    "bug_report",
    "feature_request",
    "how_to",
    "outage",
    "refund",
    "other",
)

CATEGORY_DESCRIPTIONS: Final[dict[str, str]] = {
    "billing": "Invoice, charge or subscription amount questions and corrections.",
    "account_access": "Sign-in, password, 2FA, invitation and permission problems.",
    "bug_report": "A specific feature is broken or misbehaving for the reporter.",
    "feature_request": "A request for functionality that does not exist yet.",
    "how_to": "A question about how to use existing functionality.",
    "outage": "A service-wide or multi-user unavailability or degradation.",
    "refund": "A request to return money or check the status of a refund.",
    "other": "Anything that does not fit the categories above.",
}

# Option A in Part 6.3 was the Bitext customer-support dataset
# (https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset,
# licence CDLA-Sharing-1.0, 27 intents in 11 categories). Its categories map only
# partially onto the taxonomy above: PAYMENT/INVOICE/ORDER fit billing, REFUND fits
# refund, and part of ACCOUNT fits account_access. There is no intent for outage,
# bug_report, feature_request or how_to, and CONTACT/FEEDBACK/DELIVERY/NEWSLETTER/
# SHIPPING_ADDRESS/CANCELLATION_FEE would all collapse into "other", leaving those
# categories either empty or badly skewed. The mapping below is kept so the
# decision in docs/DECISIONS.md can be audited; the training data is synthetic.
BITEXT_CATEGORY_MAP: Final[dict[str, str]] = {
    "ACCOUNT": "account_access",
    "CANCELLATION_FEE": "billing",
    "CONTACT": "other",
    "DELIVERY": "other",
    "FEEDBACK": "other",
    "INVOICE": "billing",
    "NEWSLETTER": "other",
    "ORDER": "billing",
    "PAYMENT": "billing",
    "REFUND": "refund",
    "SHIPPING_ADDRESS": "other",
}

# Taxonomy labels with no clean Bitext source category at all.
UNMAPPED_FROM_BITEXT: Final[tuple[str, ...]] = (
    "bug_report",
    "feature_request",
    "how_to",
    "outage",
)
