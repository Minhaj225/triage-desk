"""A small per-process circuit breaker around optional LLM providers."""

import time
from collections.abc import Callable
from threading import Lock

from app.services.llm.base import LlmCircuitOpen, LlmError, LlmProvider


class CircuitBreaker:
    """Open after N consecutive failures, then reject calls for a cool-down."""

    def __init__(
        self,
        *,
        failures_before_open: int = 3,
        cooldown_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failures_before_open < 1:
            raise ValueError("failures_before_open must be at least 1")
        if cooldown_seconds < 0:
            raise ValueError("cooldown_seconds must not be negative")
        self._threshold = failures_before_open
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._lock = Lock()

    @property
    def failure_count(self) -> int:
        with self._lock:
            return self._failures

    @property
    def is_open(self) -> bool:
        with self._lock:
            return self._is_open_locked()

    def _is_open_locked(self) -> bool:
        if self._opened_at is None:
            return False
        if self._clock() - self._opened_at >= self._cooldown:
            # Cool-down elapsed: allow one probe request.
            self._opened_at = None
            self._failures = 0
            return False
        return True

    def check(self) -> None:
        with self._lock:
            if self._is_open_locked():
                raise LlmCircuitOpen("provider circuit is open")

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self._threshold:
                self._opened_at = self._clock()


class GuardedProvider:
    """Provider wrapper that trips the breaker on provider errors."""

    def __init__(self, provider: LlmProvider, breaker: CircuitBreaker) -> None:
        self._provider = provider
        self._breaker = breaker
        self.name = provider.name
        self.model = provider.model

    def summarize(self, text: str) -> str | None:
        self._breaker.check()
        try:
            result = self._provider.summarize(text)
        except LlmError:
            self._breaker.record_failure()
            raise
        except Exception as exc:  # Network/JSON failures are provider failures too.
            self._breaker.record_failure()
            raise LlmError(f"{type(exc).__name__}: {exc}") from exc
        self._breaker.record_success()
        return result
