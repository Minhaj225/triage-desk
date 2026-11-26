"""Deterministic synthetic ticket generator and stratified splits.

Why synthetic: the Bitext dataset (see `ml/taxonomy.py`) has no source labels
for outage, bug_report, feature_request or how_to, so Option B from Part 6.3 is
used. The generator mixes templates with typos, casing noise and deliberate
hard negatives (billing vs refund, outage vs bug_report, how_to vs
feature_request). Metrics on this data are not real-world accuracy.
"""

import random
import re
from dataclasses import dataclass
from typing import Final

from ml.taxonomy import CATEGORIES

SEED: Final = 20260301
PER_CLASS: Final = 230
TRAIN_FRACTION: Final = 0.70
VAL_FRACTION: Final = 0.15

SUBJECTS: Final[dict[str, tuple[str, ...]]] = {
    "billing": (
        "Charged twice for this month",
        "Question about my invoice",
        "Wrong amount on my bill",
        "Unexpected charge on my card",
        "Need an invoice breakdown",
        "Subscription price changed",
        "Billing address is wrong",
        "Card was charged after cancellation",
        "Duplicate payment on my account",
        "My plan was upgraded without asking",
        "Invoice shows the wrong currency",
        "Annual charge appeared early",
    ),
    "account_access": (
        "Can't sign in to my account",
        "Locked out after password reset",
        "Two-factor code not arriving",
        "Account disabled without warning",
        "SSO login keeps looping",
        "Email change is blocked",
        "Password reset link expired",
        "No access to the admin panel",
        "Login says invalid credentials",
        "Account locked for too many attempts",
        "New phone and can't do 2FA",
        "Verification email never arrives",
    ),
    "bug_report": (
        "App crashes when I open a ticket",
        "Export button does nothing",
        "Changes are not saving",
        "CSV export fails with an error",
        "Dashboard shows a 500 error",
        "Calendar sync is broken for my account",
        "Mobile app freezes on startup",
        "Totals are wrong in the report",
        "Search returns no results",
        "File upload fails every time",
        "Notifications are duplicated",
        "Filter resets after every refresh",
    ),
    "feature_request": (
        "Please add dark mode",
        "Support for CSV export",
        "Webhook for status changes",
        "Bulk assign tickets",
        "Slack integration request",
        "Custom fields for tickets",
        "Scheduled reports would help",
        "Android tablet layout",
        "SAML single sign-on",
        "Add Spanish language support",
        "Recurring tasks",
        "More search filters",
    ),
    "how_to": (
        "How do I export my data?",
        "Where do I change my plan?",
        "Steps to invite a teammate",
        "How to set up webhooks",
        "How can I reset my password?",
        "How do I delete a project?",
        "Where can I find invoices?",
        "How to connect Slack",
        "How does the billing cycle work?",
        "How to enable two-factor auth?",
        "Guide for importing a CSV",
        "How to archive a board?",
    ),
    "outage": (
        "Everything is down",
        "Service unavailable for our team",
        "502 errors for all users",
        "Dashboard not loading at all",
        "API timeouts across the board",
        "Major incident in production",
        "Login is down for the whole team",
        "Emails are not sending",
        "Database connection errors everywhere",
        "Status page says degraded",
        "All requests are failing",
        "Outage in the EU region",
    ),
    "refund": (
        "Request a refund",
        "Refund for the annual plan",
        "Money back for a duplicate charge",
        "Cancel and refund my subscription",
        "Refund not received yet",
        "Partial refund request",
        "Question about the refund policy",
        "Refund for the wrong item",
        "Where is my refund?",
        "Refund for unused seats",
        "Refund after cancellation",
        "Duplicate payment refund",
    ),
    "other": (
        "General question about your company",
        "Partnership enquiry",
        "Press request",
        "Feature comparison question",
        "Security questionnaire",
        "Data processing agreement",
        "Where is your office?",
        "Careers question",
        "Sales contact request",
        "Accessibility feedback",
        "Compliment for the support team",
        "Cookie policy question",
    ),
}

BODIES: Final[dict[str, tuple[str, ...]]] = {
    "billing": (
        "I see two $49 charges for the same invoice. Please correct the duplicate charge.",
        "My invoice for March is $120 but my plan should be $99. Can you explain the difference?",
        "The invoice in the portal lists the wrong company name and VAT number.",
        "I was charged after I cancelled last week. Please review the billing history.",
        "Can you send a breakdown of the seats and add-ons on the latest invoice?",
        "My renewal price is higher than agreed. I do not want a refund, just a corrected bill.",
        "My card expired and the payment failed, but the account still shows as paid.",
        "There is a charge of $12 that I do not recognise on the March statement.",
        "The invoice was issued in USD although the contract is in EUR.",
        "We were moved to the annual plan without being asked, and the card was charged.",
        "I need a receipt for the payment made on the 14th for our finance team.",
        "The billing contact is still our old employee, so invoices are going to the wrong inbox.",
        "Our account was charged twice when the card was retried. Please fix the billing record.",
        "The discount code was accepted at checkout but not applied to the invoice.",
        "Could you confirm whether the next invoice includes the extra five seats?",
        "The invoice shows a late fee even though payment was sent on time.",
        "I am disputing the amount on invoice 8841, not requesting a refund at this stage.",
        "The plan price on the website differs from what we are billed each month.",
        "Please update the purchase order number on the invoice for our procurement system.",
        "The payment method on file was replaced, but the old card is still being charged.",
    ),
    "account_access": (
        "I reset my password twice and the new one is rejected at the login screen.",
        "The 2FA code never arrives on my phone, so I cannot finish signing in.",
        "Our SSO redirects back to the login page in an endless loop.",
        "My account was disabled after a failed login attempt, and no email explains why.",
        "The invitation link says it has expired, but it was sent this morning.",
        "I changed my email and now I cannot verify the new address.",
        "The admin panel returns a permission error even though I am the workspace owner.",
        "Login works on the web but the mobile app says invalid credentials.",
        "My session expires after a few seconds and I have to sign in again.",
        "I cannot accept the team invitation because the button is greyed out.",
        "Password reset emails are not arriving in my inbox or spam folder.",
        "The authenticator app was on my old phone and I cannot recover the account.",
        "Our new starter cannot access the workspace despite being added to the group.",
        "Sign-in fails with a message about an unknown username, but the account exists.",
        "The account is locked for 30 minutes after every single mistake.",
        "SAML login works for admins but not for regular agents.",
        "I need access to a project that disappeared from my sidebar.",
        "The verification SMS is delivered hours late and by then the code has expired.",
        "My role was changed to viewer and I can no longer access the settings page.",
        "The login page hangs on a blank screen after I enter my email.",
    ),
    "bug_report": (
        "The export button does nothing when I click it in the reports page.",
        "Every time I open a ticket with more than 20 replies the app crashes.",
        "Edits to the description are lost after I refresh the page.",
        "CSV export downloads a file with an error message instead of data.",
        "The dashboard shows a 500 error for my workspace but not for my colleague.",
        "Calendar sync stopped working for my account after the last update.",
        "The Android app freezes on the loading screen and never opens the queue.",
        "The totals in the weekly report do not match the tickets listed below.",
        "Search returns no results even for words that are clearly in the ticket.",
        "Uploading a PNG under 1 MB fails with a generic upload error.",
        "I get the same notification three times for one new ticket.",
        "The status filter resets every time the page polls for updates.",
        "Dragging a ticket to another column moves it back after a second.",
        "The date picker opens behind the modal and cannot be used.",
        "The API returns a 422 for a payload that worked last week.",
        "Saving a canned response strips all the formatting.",
        "The unread badge stays at three even after opening every ticket.",
        "Changing the assignee sends the ticket to the wrong person.",
        "The mobile layout cuts off the send button on small screens.",
        "Attachments over 5 MB never finish uploading and show no error.",
    ),
    "feature_request": (
        "It would be great if the dashboard had a dark mode for night shifts.",
        "Could you add a CSV export for the ticket list with all filters applied?",
        "We would like a webhook that fires whenever a ticket changes status.",
        "Please add the ability to assign many tickets to one agent at once.",
        "An integration with Slack would let our team see new tickets in a channel.",
        "We need custom fields on tickets so we can store the customer contract ID.",
        "Scheduled email reports every Monday would save us a manual step.",
        "It would help to have a tablet-friendly layout for Android devices.",
        "Please support SAML single sign-on for enterprise customers.",
        "Adding Spanish to the interface would help our support team.",
        "Could recurring tasks be created from a template?",
        "We would like filters for tags and priority saved as views.",
        "Please add Excel export in addition to the current CSV download.",
        "A daily digest of unassigned tickets would be useful for team leads.",
        "It would be nice to have a public status page we can brand.",
        "Could we keep audit logs for longer than 90 days?",
        "A keyboard shortcut for changing priority would speed up triage.",
        "We would love an option to merge two customer accounts.",
        "Please consider a mobile app for iPad with offline mode.",
        "It would help to expose ticket history through the API.",
    ),
    "how_to": (
        "How do I export all my tickets to a CSV file from the reports page?",
        "Where can I change the plan for our workspace without contacting sales?",
        "What are the steps to invite a teammate and give them agent permissions?",
        "How do I set up a webhook for ticket creation?",
        "Can you explain how to reset my password from the login page?",
        "How do I delete a project that is no longer used?",
        "Where can I download the invoices for our finance team?",
        "What is the process for connecting our Slack workspace?",
        "How does the billing cycle work for monthly plans?",
        "How do I turn on two-factor authentication for my account?",
        "Can you point me to the guide for importing tickets from a CSV?",
        "How do I archive a board once a project is finished?",
        "Where is the setting to change notification preferences?",
        "What are the steps to configure SAML with our identity provider?",
        "How can I cancel a subscription and keep the data until the end of the month?",
        "Where can I find the audit log for our workspace?",
        "How do I add a custom domain to the help centre?",
        "What is the correct way to bulk edit ticket tags?",
        "How do I create a saved view for my team's queue?",
        "Where do I enable email notifications for new assignments?",
    ),
    "outage": (
        "Our whole team gets a 502 error when opening the dashboard since 09:00 UTC.",
        "The API is timing out for every request across all regions right now.",
        "Nobody in the company can sign in; the login page returns a gateway error.",
        "All ticket pages are unavailable and the status page still says operational.",
        "Emails from the platform stopped going out for all our customers an hour ago.",
        "Every workspace in the EU region is showing an outage banner.",
        "The service is down, and retries do not help for any of our users.",
        "Webhooks have not been delivered for two hours for any event type.",
        "Our entire support team cannot load the queue, not just one account.",
        "File storage is unavailable, so no attachment opens for anyone.",
        "Search is failing globally with a cluster unavailable message.",
        "Production is unreachable from every network we have tried.",
        "The mobile app and the web app are both down for all agents.",
        "We are seeing 503 responses on every endpoint since the deploy.",
        "The database connection pool is exhausted and all requests fail.",
        "Nothing loads for our organisation, including the admin settings.",
        "Real-time updates and page loads are failing for the whole tenant.",
        "The status page reports a major incident affecting all customers.",
        "All integrations are failing with connection refused errors.",
        "The platform has been unavailable for 30 minutes for everyone on our plan.",
    ),
    "refund": (
        "I would like a full refund for the annual plan I purchased last week.",
        "Please refund the duplicate charge of $49 on my card.",
        "We cancelled within the trial window, so please return the payment.",
        "I have not received the refund you promised on the 3rd, can you check it?",
        "Can we get a partial refund for the two seats we never used?",
        "What does your refund policy say for monthly subscriptions?",
        "The wrong plan was purchased by mistake and I need my money back.",
        "Where is my refund? It has been ten business days already.",
        "Please refund the unused portion of the contract after cancellation.",
        "I was charged twice and would like one of the payments returned.",
        "The upgrade failed but the card was still charged, so please refund it.",
        "Can you refund the onboarding fee since the project was cancelled?",
        "I want to cancel and receive a refund for the remaining months.",
        "The refund was issued to the wrong card, so it never reached me.",
        "Please return the payment for the add-on we removed last month.",
        "I am requesting my money back under the 30-day guarantee.",
        "The duplicate invoice was paid twice, and I need the extra payment refunded.",
        "Can you confirm the refund amount before you process it?",
        "I cancelled the subscription but the refund has not appeared on my statement.",
        "We were billed for a plan we downgraded from, so please refund the difference.",
    ),
    "other": (
        "Do you offer a discount for non-profit organisations?",
        "We are a consultancy interested in reselling your product, who should we contact?",
        "A journalist is writing about support tooling and would like a comment.",
        "How does your product compare with the other tools in this category?",
        "Please send your security questionnaire so our procurement team can review it.",
        "Could you share a data processing agreement for our legal review?",
        "What is the address of your head office for a courier delivery?",
        "Are you hiring support engineers in Europe at the moment?",
        "I would like to speak to someone in sales about a large team plan.",
        "The colour contrast in the help centre is hard to read with low vision.",
        "Just wanted to say the support agent who helped me yesterday was excellent.",
        "Where can I read the cookie policy for the marketing website?",
        "There is a typo on the pricing page under the enterprise column.",
        "Do you have training materials we can share with new agents?",
        "Is there a community forum where customers can ask each other questions?",
        "Who handles press and analyst enquiries at your company?",
        "We are evaluating vendors and need a reference customer in healthcare.",
        "Can you confirm whether your company is ISO 27001 certified?",
        "I found your product through a podcast and wanted to learn more.",
        "Please remove my email from your marketing list.",
    ),
}


def _normalise_for_dedupe(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _add_noise(text: str, rng: random.Random) -> str:
    """Apply at most one realistic noise operation; deterministic for a seed."""
    operation = rng.choice(
        ("none", "typo", "lower", "upper", "punctuation", "prefix", "suffix", "spacing")
    )
    if operation == "none":
        return text
    if operation == "lower":
        return text[0].lower() + text[1:]
    if operation == "upper":
        return text.upper()
    if operation == "punctuation":
        return text.replace(",", "").replace(".", "").rstrip("?")
    if operation == "prefix":
        return rng.choice(("Hi team, ", "Hello, ", "hey ", "URGENT: ")) + text
    if operation == "suffix":
        return text + rng.choice((" Thanks!", " Please help.", " ASAP", " thanks in advance"))
    if operation == "spacing":
        return text.replace(" ", "  ", 1)
    # typo: swap or drop a character in a long word
    words = text.split(" ")
    candidates = [index for index, word in enumerate(words) if len(word) > 5]
    if not candidates:
        return text
    index = rng.choice(candidates)
    word = words[index]
    position = rng.randrange(1, len(word) - 2)
    if rng.random() < 0.5:
        word = word[:position] + word[position + 1] + word[position] + word[position + 2 :]
    else:
        word = word[:position] + word[position + 1 :]
    words[index] = word
    return " ".join(words)


@dataclass(frozen=True, slots=True)
class Example:
    text: str
    category: str


@dataclass(frozen=True, slots=True)
class Splits:
    train: tuple[Example, ...]
    validation: tuple[Example, ...]
    test: tuple[Example, ...]

    def counts(self) -> dict[str, int]:
        return {
            "train": len(self.train),
            "validation": len(self.validation),
            "test": len(self.test),
        }


def generate_examples(*, seed: int = SEED, per_class: int = PER_CLASS) -> list[Example]:
    """Generate a balanced, de-duplicated corpus.

    Each category combines every subject with a body template, so there are
    12 * 20 = 240 base combinations before noise. Exact duplicates after noise
    are dropped (first occurrence wins).
    """
    if per_class < 1:
        raise ValueError("per_class must be positive")
    rng = random.Random(seed)
    examples: list[Example] = []
    seen: set[str] = set()

    for category in CATEGORIES:
        subjects = SUBJECTS[category]
        bodies = BODIES[category]
        candidates = [f"{subject}. {body}" for subject in subjects for body in bodies]
        rng.shuffle(candidates)
        added = 0
        for candidate in candidates:
            if added >= per_class:
                break
            text = _add_noise(candidate, rng)
            key = _normalise_for_dedupe(text)
            if key in seen:
                continue
            seen.add(key)
            examples.append(Example(text=text, category=category))
            added += 1
        if added < per_class:
            raise RuntimeError(
                f"generator produced only {added} examples for {category}; per_class too high"
            )
    return examples


def split_examples(
    examples: list[Example],
    *,
    seed: int = SEED,
    train_fraction: float = TRAIN_FRACTION,
    val_fraction: float = VAL_FRACTION,
) -> Splits:
    """Stratified 70/15/15 split with no text overlap between splits."""
    if not 0 < train_fraction < 1 or not 0 < val_fraction < 1:
        raise ValueError("fractions must be between 0 and 1")
    if train_fraction + val_fraction >= 1:
        raise ValueError("train + validation fractions must leave room for test")

    rng = random.Random(seed)
    by_category: dict[str, list[Example]] = {category: [] for category in CATEGORIES}
    for example in examples:
        by_category[example.category].append(example)

    train: list[Example] = []
    validation: list[Example] = []
    test: list[Example] = []
    for category in CATEGORIES:
        rows = by_category[category]
        rng.shuffle(rows)
        total = len(rows)
        n_train = int(total * train_fraction)
        n_val = int(total * val_fraction)
        train.extend(rows[:n_train])
        validation.extend(rows[n_train : n_train + n_val])
        test.extend(rows[n_train + n_val :])

    train_keys = {_normalise_for_dedupe(row.text) for row in train}
    val_keys = {_normalise_for_dedupe(row.text) for row in validation}
    test_keys = {_normalise_for_dedupe(row.text) for row in test}
    if train_keys & test_keys or val_keys & test_keys or train_keys & val_keys:
        raise RuntimeError("duplicate text leaked across splits")

    rng.shuffle(train)
    rng.shuffle(validation)
    rng.shuffle(test)
    return Splits(train=tuple(train), validation=tuple(validation), test=tuple(test))


def load_splits(*, seed: int = SEED, per_class: int = PER_CLASS) -> Splits:
    return split_examples(generate_examples(seed=seed, per_class=per_class), seed=seed)
