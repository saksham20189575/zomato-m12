"""Recommendation engine: prompts, LLM client, orchestration."""

from restaurant_rec.engine.llm_client import LLMClient, LLMError
from restaurant_rec.engine.recommend import recommend

__all__ = ["LLMClient", "LLMError", "recommend"]
