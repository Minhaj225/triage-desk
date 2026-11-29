"""Select and guard the configured summary provider."""

from functools import lru_cache

from app.config import get_settings
from app.logging import get_logger
from app.services.llm.base import LlmProvider
from app.services.llm.breaker import CircuitBreaker, GuardedProvider
from app.services.llm.gemini import GeminiProvider
from app.services.llm.noop import NoopProvider
from app.services.llm.ollama import OllamaProvider

logger = get_logger("services.llm")


def build_provider() -> LlmProvider:
    settings = get_settings()
    provider: LlmProvider
    if settings.llm_provider == "ollama":
        if not settings.ollama_url:
            logger.warning("llm_ollama_url_missing", provider="ollama")
            return NoopProvider()
        provider = OllamaProvider(
            settings.ollama_url,
            settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    elif settings.llm_provider == "gemini":
        api_key = settings.gemini_api_key.get_secret_value()
        if not api_key:
            logger.warning("llm_gemini_key_missing", provider="gemini")
            return NoopProvider()
        provider = GeminiProvider(
            api_key,
            settings.gemini_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    else:
        return NoopProvider()

    return GuardedProvider(
        provider,
        CircuitBreaker(
            failures_before_open=settings.llm_failures_before_open,
            cooldown_seconds=settings.llm_cooldown_seconds,
        ),
    )


@lru_cache(maxsize=1)
def get_provider() -> LlmProvider:
    """One provider (and breaker) per worker process."""
    return build_provider()
