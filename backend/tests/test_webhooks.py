import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import pytest
from app.errors import ApiError
from app.services.webhooks import TOLERANCE_SECONDS, sign_payload, verify_payload

SECRET = "unit-test-webhook-secret-with-32-characters"
BODY = b'{"subject":"Help","body":"Broken","requester_email":"a@example.com"}'
NOW = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
TIMESTAMP = str(int(NOW.timestamp()))


def test_signature_matches_the_documented_construction() -> None:
    expected = hmac.new(
        SECRET.encode(), TIMESTAMP.encode() + b"." + BODY, hashlib.sha256
    ).hexdigest()
    assert sign_payload(TIMESTAMP, BODY, SECRET) == f"sha256={expected}"


def test_valid_signature_passes() -> None:
    verify_payload(
        timestamp=TIMESTAMP,
        signature=sign_payload(TIMESTAMP, BODY, SECRET),
        body=BODY,
        secret=SECRET,
        now=NOW,
    )


def test_tampered_body_is_rejected() -> None:
    signature = sign_payload(TIMESTAMP, BODY, SECRET)
    with pytest.raises(ApiError) as excinfo:
        verify_payload(
            timestamp=TIMESTAMP,
            signature=signature,
            body=BODY + b" ",
            secret=SECRET,
            now=NOW,
        )
    assert excinfo.value.status_code == 401
    assert excinfo.value.code == "invalid_signature"


def test_wrong_secret_is_rejected() -> None:
    with pytest.raises(ApiError):
        verify_payload(
            timestamp=TIMESTAMP,
            signature=sign_payload(TIMESTAMP, BODY, "another-secret-with-32-characters-ok"),
            body=BODY,
            secret=SECRET,
            now=NOW,
        )


def test_stale_timestamp_is_rejected() -> None:
    old = str(int((NOW - timedelta(seconds=TOLERANCE_SECONDS + 1)).timestamp()))
    with pytest.raises(ApiError) as excinfo:
        verify_payload(
            timestamp=old,
            signature=sign_payload(old, BODY, SECRET),
            body=BODY,
            secret=SECRET,
            now=NOW,
        )
    assert excinfo.value.code == "stale_timestamp"


def test_future_timestamp_is_rejected() -> None:
    future = str(int((NOW + timedelta(seconds=TOLERANCE_SECONDS + 1)).timestamp()))
    with pytest.raises(ApiError):
        verify_payload(
            timestamp=future,
            signature=sign_payload(future, BODY, SECRET),
            body=BODY,
            secret=SECRET,
            now=NOW,
        )


@pytest.mark.parametrize(
    "timestamp,signature",
    [(None, None), (TIMESTAMP, None), (None, "sha256=x")],
)
def test_missing_headers_are_rejected(timestamp: str | None, signature: str | None) -> None:
    with pytest.raises(ApiError):
        verify_payload(
            timestamp=timestamp,
            signature=signature,
            body=BODY,
            secret=SECRET,
            now=NOW,
        )


def test_non_numeric_timestamp_is_rejected() -> None:
    with pytest.raises(ApiError):
        verify_payload(
            timestamp="yesterday",
            signature="sha256=abc",
            body=BODY,
            secret=SECRET,
            now=NOW,
        )
