"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


class Settings(BaseSettings):
    """Runtime configuration for restaurant_rec.

    Values are read from environment variables and an optional `.env` file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    llm_api_key: str | None = Field(
        default=None,
        description="Groq API key (LLM_API_KEY or GROQ_API_KEY)",
        validation_alias=AliasChoices("LLM_API_KEY", "GROQ_API_KEY", "llm_api_key"),
    )
    llm_base_url: str = Field(
        default=DEFAULT_GROQ_BASE_URL,
        description="OpenAI-compatible API base URL (Groq by default)",
        validation_alias=AliasChoices("LLM_BASE_URL", "llm_base_url"),
    )
    llm_model: str = Field(
        default=DEFAULT_GROQ_MODEL,
        description="Groq chat model name",
        validation_alias=AliasChoices("LLM_MODEL", "llm_model"),
    )
    llm_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        description="HTTP timeout for LLM calls",
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS", "llm_timeout_seconds"),
    )
    llm_max_retries: int = Field(
        default=1,
        ge=0,
        description="Extra attempts after the first LLM failure (1 = one retry)",
        validation_alias=AliasChoices("LLM_MAX_RETRIES", "llm_max_retries"),
    )

    candidate_limit: int = Field(
        default=20,
        ge=1,
        description="Max restaurants sent to the LLM",
    )
    top_n: int = Field(
        default=5,
        ge=1,
        description="Number of recommendations returned",
    )
    additional_max_length: int = Field(
        default=500,
        ge=1,
        description="Max characters of soft preferences passed to the LLM",
        validation_alias=AliasChoices(
            "ADDITIONAL_MAX_LENGTH", "additional_max_length"
        ),
    )

    data_path: Path = Field(
        default=Path("data/processed/restaurants.parquet"),
        description="Path to the processed restaurant store",
    )

    budget_low_max: float | None = Field(
        default=None,
        description="Max cost_for_two for low budget band (optional override)",
    )
    budget_med_max: float | None = Field(
        default=None,
        description="Max cost_for_two for medium budget band (optional override)",
    )

    @field_validator("candidate_limit", "top_n")
    @classmethod
    def _positive_limits(cls, value: int) -> int:
        if value < 1:
            raise ValueError("must be >= 1")
        return value

    @field_validator("llm_base_url")
    @classmethod
    def _normalize_base_url(cls, value: str) -> str:
        stripped = value.strip().rstrip("/")
        return stripped or DEFAULT_GROQ_BASE_URL

    @model_validator(mode="after")
    def _cross_field_rules(self) -> Settings:
        if self.top_n > self.candidate_limit:
            raise ValueError(
                f"TOP_N ({self.top_n}) must be <= CANDIDATE_LIMIT ({self.candidate_limit})"
            )
        if (
            self.budget_low_max is not None
            and self.budget_med_max is not None
            and self.budget_low_max >= self.budget_med_max
        ):
            raise ValueError(
                "BUDGET_LOW_MAX must be < BUDGET_MED_MAX when both are set"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
