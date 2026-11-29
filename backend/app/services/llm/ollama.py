"""Ollama provider: free local inference over the HTTP API."""

import httpx

from app.services.llm.base import LlmError, build_prompt, clean_summary


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout_seconds: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model = model
        self._timeout = timeout_seconds
        self._transport = transport

    def summarize(self, text: str) -> str | None:
        payload = {
            "model": self.model,
            "prompt": build_prompt(text),
            "stream": False,
            # Room for a reasoning model's trace plus the final two sentences;
            # clean_summary strips anything before the closing think tag.
            "options": {"temperature": 0.2, "num_predict": 400},
        }
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(f"{self._base_url}/api/generate", json=payload)
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LlmError(f"{type(exc).__name__}: {exc}") from exc

        if not isinstance(body, dict):
            raise LlmError("Ollama returned an unexpected payload")
        value = body.get("response")
        if value is not None and not isinstance(value, str):
            raise LlmError("Ollama response was not text")
        return clean_summary(value)
