"""Provider-agnostic contract for optional ticket summaries."""

import re
from typing import Protocol, runtime_checkable

SUMMARY_PROMPT = (
    "Summarise the support ticket below in at most two plain sentences. "
    "State the problem and any concrete impact. Do not invent facts, names or "
    "numbers that are not in the ticket.\n\nTicket:\n"
)
MAX_SUMMARY_CHARS = 800
MAX_PROMPT_BODY_CHARS = 6000


class LlmError(RuntimeError):
    """A provider could not produce a summary."""


class LlmCircuitOpen(LlmError):
    """The circuit breaker is cooling down after repeated provider failures."""


@runtime_checkable
class LlmProvider(Protocol):
    """Minimal interface implemented by every provider."""

    name: str
    model: str

    def summarize(self, text: str) -> str | None:
        """Return a short plain-text summary, or None when there is nothing to add."""
        ...


def clean_summary(value: str | None) -> str | None:
    """Collapse whitespace, drop a reasoning trace and bound the stored summary."""
    if value is None:
        return None
    text = value.strip()
    # Qwen-style reasoning models put their scratchpad in the same field, ending
    # it with a closing think tag. An unfinished trace is not a summary.
    closing = text.lower().rfind("</think>")
    if closing >= 0:
        text = text[closing + len("</think>") :]
    elif re.match(r"^\s*(<think|<thinking|thinking:)", text, flags=re.IGNORECASE):
        return None
    summary = " ".join(text.split()).strip()
    if not summary:
        return None
    return summary[:MAX_SUMMARY_CHARS]


def build_prompt(text: str) -> str:
    return SUMMARY_PROMPT + text[:MAX_PROMPT_BODY_CHARS] + "\n\nAnswer with only the summary."
