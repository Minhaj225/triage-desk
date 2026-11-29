"""Gemini provider using the free-tier Generative Language REST API."""

import httpx

from app.services.llm.base import LlmError, build_prompt, clean_summary

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout_seconds: float = 20.0,
        base_url: str = GEMINI_BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for the Gemini provider")
        self._api_key = api_key
        self.model = model
        self._timeout = timeout_seconds
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    def summarize(self, text: str) -> str | None:
        payload = {
            "contents": [{"role": "user", "parts": [{"text": build_prompt(text)}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 160},
        }
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(
                    f"{self._base_url}/{self.model}:generateContent",
                    headers={"x-goog-api-key": self._api_key},
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LlmError(f"{type(exc).__name__}: {exc}") from exc

        return clean_summary(self._extract_text(body))

    @staticmethod
    def _extract_text(body: object) -> str | None:
        if not isinstance(body, dict):
            raise LlmError("Gemini returned an unexpected payload")
        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            return None
        first = candidates[0]
        if not isinstance(first, dict):
            return None
        content = first.get("content")
        if not isinstance(content, dict):
            return None
        parts = content.get("parts")
        if not isinstance(parts, list):
            return None
        texts = [
            part["text"]
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        return "\n".join(texts) if texts else None
