"""Cleaning and truncation for classifier/embedding input."""

import re
import unicodedata

DEFAULT_MAX_CHARS = 2000

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\ufeff]")
_WHITESPACE = re.compile(r"\s+")
_HTML_TAG = re.compile(r"<[^>]{1,200}>")


def clean_text(text: str) -> str:
    """Normalise unicode, drop control/zero-width characters and tags, collapse space."""
    normalised = unicodedata.normalize("NFKC", text)
    normalised = _ZERO_WIDTH.sub("", normalised)
    normalised = _CONTROL_CHARS.sub(" ", normalised)
    normalised = _HTML_TAG.sub(" ", normalised)
    return _WHITESPACE.sub(" ", normalised).strip()


def prepare_text(subject: str, body: str, *, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Build the single string that is embedded for a ticket.

    The subject carries most of the intent signal, so it is kept first and only
    later truncated; long bodies are cut to keep embedding cost predictable.
    """
    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    parts = [clean_text(subject), clean_text(body)]
    combined = ". ".join(part for part in parts if part)
    if len(combined) <= max_chars:
        return combined
    return combined[:max_chars].rstrip()
