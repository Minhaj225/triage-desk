import pytest
from app.services.text_prep import clean_text, prepare_text


def test_clean_text_collapses_space_and_strips_markup() -> None:
    cleaned = clean_text("  <p>Hello\u200b   world</p>\n\n Thanks  ")
    assert cleaned == "Hello world Thanks"


def test_prepare_text_joins_subject_and_body() -> None:
    assert prepare_text("Billing question", "I was charged twice.") == (
        "Billing question. I was charged twice."
    )


def test_prepare_text_keeps_subject_first_when_truncating() -> None:
    text = prepare_text("Short subject", "x" * 500, max_chars=40)
    assert text.startswith("Short subject")
    assert len(text) == 40


def test_prepare_text_skips_empty_parts() -> None:
    assert prepare_text("", "Body only") == "Body only"
    assert prepare_text("Subject only", "") == "Subject only"


def test_prepare_text_rejects_non_positive_limit() -> None:
    with pytest.raises(ValueError):
        prepare_text("Subject", "Body", max_chars=0)
