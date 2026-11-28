"""Submit a realistic demo batch through the running API (Phase 5).

Examples:
    TRIAGEDESK_API_KEY=... make seed
    TRIAGEDESK_API_KEY=... TRIAGEDESK_ADMIN_EMAIL=... TRIAGEDESK_ADMIN_PASSWORD=... make seed
"""

import argparse
import os
import random
import time
from dataclasses import dataclass
from typing import Final

import httpx

SEED = 20260301
DEFAULT_COUNT = 150
DUPLICATE_COUNT = 10
OUTAGE_BURST = 8
TIERS: Final[tuple[str, ...]] = ("free", "free", "pro", "enterprise")

SUBJECTS: Final[dict[str, tuple[str, ...]]] = {
    "billing": (
        "Invoice total does not match our plan",
        "Charged twice for the March invoice",
        "Proration after our upgrade looks wrong",
        "VAT number missing from this month's invoice",
        "Card payment failed but we were charged",
        "Annual renewal amount is higher than quoted",
        "Need a credit note for the cancelled seats",
        "Invoice currency does not match our contract",
        "Purchase order number missing from the invoice",
        "Usage overage charge needs an explanation",
        "Discount was not applied to the renewal",
        "Invoice email never arrived",
        "Billing contact needs to be updated",
        "Duplicate line item on the February bill",
        "Tax rate on our invoice looks incorrect",
        "Payment method update keeps failing",
        "Need invoices split by department",
        "Subscription quantity is wrong on the bill",
        "Invoice shows a plan we cancelled",
    ),
    "account_access": (
        "Cannot log in after password reset",
        "Two-factor code is not accepted",
        "Invited teammate cannot access the workspace",
        "Locked out of the admin account",
        "SSO login loops back to the sign-in page",
        "Password reset email never arrives",
        "Cannot remove a former employee's access",
        "Session expires after a few minutes",
        "Magic link says it has already been used",
        "New device is not recognised for 2FA",
        "Cannot change the account owner",
        "Team member sees the wrong workspace",
        "API key login is rejected",
        "Account is disabled without explanation",
        "Need to transfer admin rights to a colleague",
        "Email change confirmation does not work",
        "Cannot accept the workspace invitation",
        "Mobile app signs me out constantly",
        "Permissions changed after the role update",
    ),
    "bug_report": (
        "Export CSV button returns 500",
        "Filters reset every time the page reloads",
        "Dashboard charts show the wrong totals",
        "Attachment upload silently fails",
        "Search returns no results for exact subjects",
        "Ticket timestamps are one hour off",
        "Bulk assign only updates the first ticket",
        "Dark mode turns some labels invisible",
        "Pagination skips tickets on the second page",
        "SLA countdown does not update",
        "Duplicate tickets appear twice in the queue",
        "Email notifications arrive several hours late",
        "Comment box loses text on submit",
        "Sorting by priority mixes up p1 and p4",
        "Mobile layout cuts off the action buttons",
        "API returns 422 for a valid payload",
        "New ticket form submits twice",
        "Category filter shows the wrong category",
        "Timeline does not refresh after an override",
    ),
    "feature_request": (
        "Add Slack notifications for new tickets",
        "Support scheduled reports",
        "Bulk assign tickets from the queue",
        "Add a dark mode to the dashboard",
        "Export the event timeline as JSON",
        "Add saved filters for the queue",
        "Send a webhook when a ticket breaches SLA",
        "Allow custom SLA targets per customer",
        "Add a Kanban view for the queue",
        "Show agent workload on the dashboard",
        "Add Microsoft Teams notifications",
        "Support attaching screenshots by paste",
        "Add a public status page integration",
        "Allow merging duplicate clusters manually",
        "Add per-category auto-assignment rules",
        "Provide a weekly digest email",
        "Add keyboard shortcuts to the queue",
        "Support CSV import of historical tickets",
        "Show similar tickets on the ingest response",
    ),
    "how_to": (
        "How do I invite a teammate?",
        "Where can I change our notification settings?",
        "How do I export a filtered ticket list?",
        "How do I archive a resolved ticket?",
        "Can I rename a workspace?",
        "How do I set up an API key?",
        "Where do I find the webhook secret?",
        "How do I change a ticket's priority?",
        "Can I merge two duplicate tickets?",
        "How do I add a new agent?",
        "Where can I see SLA performance?",
        "How do I configure business hours?",
        "Can I customise the category list?",
        "How do I rotate an API key?",
        "Where do I download the audit log?",
        "How do I reorder the queue columns?",
        "Can I limit who receives notifications?",
        "How do I test a webhook signature?",
        "Where can I see failed jobs?",
    ),
    "outage": (
        "Dashboard is down for our whole team",
        "Outage: API requests return 502",
        "Team cannot log in to the dashboard",
        "Service unavailable since this morning",
        "Webhooks are not being delivered",
        "Search is timing out across the workspace",
        "Attachments fail to download for everyone",
        "Login page returns a gateway error",
        "API latency has increased dramatically",
        "Ticket creation is timing out",
        "Dashboard shows stale data for all users",
        "Email ingest has stopped working",
        "Realtime updates are not arriving",
        "File uploads return 503 for large files",
        "Metrics endpoint is unreachable",
        "Worker queue is not processing tickets",
        "All requests fail with a TLS error",
        "Database errors on the queue page",
        "Site is unreachable from our network",
    ),
    "refund": (
        "Refund not received",
        "Requesting a refund for the duplicate charge",
        "Refund status for last month's cancellation",
        "Partial refund still pending",
        "Refund went to the wrong card",
        "Need a refund for unused seats",
        "Cancellation refund is short by one month",
        "Refund approved but not processed",
        "Duplicate refund issued by mistake",
        "Refund for the annual plan after downgrade",
        "Refund request for a failed payment",
        "Store credit instead of a card refund",
        "Refund missing for the add-on purchase",
        "Refund timeline after contract termination",
        "Refund for the duplicate invoice payment",
        "Refund confirmation needed for finance",
        "Refund split across two cards",
        "Overpayment refund has not arrived",
        "Refund for the onboarding fee",
    ),
    "other": (
        "Question about your data processing agreement",
        "Partnership enquiry",
        "Need a copy of our invoices for the auditor",
        "Feedback on the new queue layout",
        "Request for a security questionnaire",
        "Press enquiry about the product roadmap",
        "Need a signed order form",
        "Request to be removed from marketing email",
        "Question about data residency options",
        "Vendor onboarding documents required",
        "Complaint about the support experience",
        "Request for a sales demo",
        "Legal hold on account data",
        "Accessibility feedback on the dashboard",
        "Need a W-9 for our finance team",
        "Question about the subprocessors list",
        "Request for a reference customer",
        "Bug bounty submission",
        "Report a security vulnerability",
    ),
}

MODIFIERS: Final[tuple[str, ...]] = (
    "This started after the latest update.",
    "It happens on both Chrome and Firefox.",
    "Our whole team is affected.",
    "I can reproduce it every time.",
    "It worked fine yesterday.",
    "Please advise on the next steps.",
    "We are on the Team plan.",
    "This is time-sensitive for us.",
    "The reference number is on the invoice.",
    "I have attached a screenshot of the error.",
)

OUTAGE_BURST_SUBJECT = "Major outage: dashboard unavailable"
OUTAGE_BURST_BODY = (
    "All agents see a 502 error when opening the dashboard. This is blocking our "
    "support shift and we need an update as soon as possible."
)


@dataclass(frozen=True, slots=True)
class SeedTicket:
    subject: str
    body: str
    customer_tier: str


def build_tickets(count: int = DEFAULT_COUNT) -> list[SeedTicket]:
    """Deterministic batch with one burst of near-identical tickets and exact duplicates."""
    if count < DUPLICATE_COUNT + OUTAGE_BURST + len(SUBJECTS):
        raise ValueError("count is too small for the demo mix")

    rng = random.Random(SEED)
    categories = list(SUBJECTS)
    varied_count = count - DUPLICATE_COUNT - OUTAGE_BURST
    tickets: list[SeedTicket] = []
    for index in range(varied_count):
        category = categories[index % len(categories)]
        subject = SUBJECTS[category][index // len(categories) % len(SUBJECTS[category])]
        tickets.append(
            SeedTicket(
                subject=subject,
                body=f"{subject}. {rng.choice(MODIFIERS)}",
                customer_tier=rng.choice(TIERS),
            )
        )

    for donor in rng.sample(tickets, DUPLICATE_COUNT):
        tickets.append(donor)

    for index in range(OUTAGE_BURST):
        team = "" if index < 3 else f" Team {index + 1} is affected."
        tickets.append(
            SeedTicket(
                subject=OUTAGE_BURST_SUBJECT,
                body=f"{OUTAGE_BURST_BODY}{team}",
                customer_tier="enterprise",
            )
        )
    return tickets


def _post_ticket(
    client: httpx.Client,
    api_key: str,
    ticket: SeedTicket,
    *,
    external_id: str,
) -> str | None:
    payload = {
        "external_id": external_id,
        "subject": ticket.subject,
        "body": ticket.body,
        "requester_email": "customer@example.com",
        "customer_tier": ticket.customer_tier,
    }
    for _attempt in range(5):
        response = client.post("/api/v1/tickets", json=payload, headers={"X-API-Key": api_key})
        if response.status_code == 429:
            # Sleep past the whole fixed window; capping below Retry-After just
            # burns retries inside the same minute.
            retry_after = int(response.headers.get("Retry-After", "30"))
            time.sleep(min(max(retry_after, 1), 65))
            continue
        response.raise_for_status()
        return str(response.json()["id"])
    return None


def _wait_until_settled(client: httpx.Client, headers: dict[str, str], timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        busy = False
        for ticket_status in ("pending", "processing"):
            response = client.get(
                "/api/v1/tickets",
                params={"status": ticket_status, "limit": 1},
                headers=headers,
            )
            response.raise_for_status()
            if response.json()["items"]:
                busy = True
                break
        if not busy:
            return
        time.sleep(2)


def _summarise(
    client: httpx.Client, headers: dict[str, str], ids: set[str]
) -> tuple[dict[str, int], dict[str, int], dict[str, int], int]:
    statuses: dict[str, int] = {}
    categories: dict[str, int] = {}
    priorities: dict[str, int] = {}
    duplicates = 0
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        params: dict[str, str | int] = {"limit": 100}
        if cursor is not None:
            params["cursor"] = cursor
        response = client.get("/api/v1/tickets", params=params, headers=headers)
        response.raise_for_status()
        page = response.json()
        for ticket in page["items"]:
            if ticket["id"] in seen:
                continue
            seen.add(ticket["id"])
            if ticket["id"] not in ids:
                continue
            statuses[ticket["status"]] = statuses.get(ticket["status"], 0) + 1
            if ticket["category"]:
                categories[ticket["category"]] = categories.get(ticket["category"], 0) + 1
            if ticket["priority"]:
                priorities[ticket["priority"]] = priorities.get(ticket["priority"], 0) + 1
            if ticket["duplicate_of_id"]:
                duplicates += 1
        cursor = page["next_cursor"]
        if cursor is None:
            break
    return statuses, categories, priorities, duplicates


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed TriageDesk with demo tickets")
    parser.add_argument(
        "--api-url",
        default=os.environ.get("TRIAGEDESK_API_URL", "http://localhost:8000"),
    )
    parser.add_argument("--api-key", default=os.environ.get("TRIAGEDESK_API_KEY", ""))
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--no-wait", action="store_true")
    args = parser.parse_args(argv)

    api_key = str(args.api_key)
    if not api_key:
        print(
            "TRIAGEDESK_API_KEY is not set. Create an API key as an admin and retry:\n"
            '  curl -s -X POST $API/api/v1/api-keys -H "Authorization: Bearer $TOKEN" '
            '-H "Content-Type: application/json" -d \'{"name":"seed"}\'',
        )
        return 2

    tickets = build_tickets(int(args.count))
    run_id = int(time.time())
    submitted: list[str] = []
    with httpx.Client(base_url=str(args.api_url), timeout=30.0) as client:
        for index, ticket in enumerate(tickets, start=1):
            ticket_id = _post_ticket(client, api_key, ticket, external_id=f"seed-{run_id}-{index}")
            if ticket_id is None:
                print(f"gave up on ticket {index} after repeated rate limiting")
                return 1
            submitted.append(ticket_id)
            if index % 25 == 0:
                print(f"submitted {index}/{len(tickets)}")
    print(f"submitted {len(submitted)} tickets")

    email = os.environ.get("TRIAGEDESK_ADMIN_EMAIL", "")
    password = os.environ.get("TRIAGEDESK_ADMIN_PASSWORD", "")
    if args.no_wait:
        return 0
    if not email or not password:
        print(
            "set TRIAGEDESK_ADMIN_EMAIL and TRIAGEDESK_ADMIN_PASSWORD to wait for "
            "triage and print a summary"
        )
        return 0

    with httpx.Client(base_url=str(args.api_url), timeout=30.0) as client:
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        _wait_until_settled(client, headers, float(args.timeout))
        statuses, categories, priorities, duplicates = _summarise(client, headers, set(submitted))

    print(f"statuses: {statuses}")
    print(f"categories: {dict(sorted(categories.items()))}")
    print(f"priorities: {dict(sorted(priorities.items()))}")
    print(f"duplicates linked: {duplicates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
