"""Groq LLM client via the OpenAI-compatible Chat Completions API."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from restaurant_rec.config import Settings, get_settings

logger = logging.getLogger(__name__)

DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class LLMError(Exception):
    """Raised when the LLM call fails or is misconfigured."""


class ChatCompleter(Protocol):
    """Minimal protocol for injecting a mock in tests."""

    def complete(self, messages: list[dict[str, str]]) -> str: ...


class LLMClient:
    """Thin wrapper around the OpenAI SDK pointed at Groq."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: Any | None = None

    @property
    def api_key(self) -> str | None:
        return self.settings.llm_api_key

    @property
    def base_url(self) -> str:
        return self.settings.llm_base_url or DEFAULT_GROQ_BASE_URL

    @property
    def model(self) -> str:
        return self.settings.llm_model

    def _ensure_client(self) -> Any:
        if not self.api_key:
            raise LLMError(
                "Missing LLM API key. Set LLM_API_KEY or GROQ_API_KEY in the environment."
            )
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover
                raise LLMError(
                    "The 'openai' package is required for Groq calls. "
                    "Install with: pip install openai"
                ) from exc
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.settings.llm_timeout_seconds,
            )
        return self._client

    def complete(self, messages: list[dict[str, str]]) -> str:
        """Call chat completions and return the assistant message content."""
        client = self._ensure_client()
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.2,
            )
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 — map provider errors to LLMError
            logger.warning("LLM request failed: %s", type(exc).__name__)
            raise LLMError(f"LLM request failed: {type(exc).__name__}") from exc

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMError("LLM response missing message content") from exc

        if content is None or not str(content).strip():
            raise LLMError("LLM returned empty content")
        return str(content)
