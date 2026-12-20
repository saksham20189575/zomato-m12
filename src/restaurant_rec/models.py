"""Shared Pydantic schemas for preferences, restaurants, and recommendations."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class BudgetBand(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class UserPreferences(BaseModel):
    """User input used to filter and personalize recommendations."""

    location: str = Field(..., min_length=1, description="City or area, e.g. Bangalore")
    budget: BudgetBand = Field(..., description="Budget band")
    cuisine: str | None = Field(
        default=None,
        description="Preferred cuisine, e.g. Italian",
    )
    min_rating: float = Field(
        default=0.0,
        ge=0.0,
        le=5.0,
        description="Minimum restaurant rating",
    )
    additional: str | None = Field(
        default=None,
        max_length=1000,
        description="Soft preferences (family-friendly, quiet, etc.)",
    )

    @field_validator("location")
    @classmethod
    def _location_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("location must not be blank")
        return stripped

    @field_validator("cuisine", "additional")
    @classmethod
    def _empty_str_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class Restaurant(BaseModel):
    """Canonical restaurant record after ingestion/normalization."""

    id: str
    name: str
    location: str
    cuisine: list[str] = Field(default_factory=list)
    cost_for_two: float | None = None
    budget_band: BudgetBand | None = None
    rating: float | None = None
    votes: int | None = None
    address: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class Recommendation(BaseModel):
    """A single ranked recommendation ready for display."""

    rank: int = Field(..., ge=1)
    name: str
    cuisine: list[str] = Field(default_factory=list)
    rating: float | None = None
    estimated_cost: float | None = None
    budget_band: BudgetBand | None = None
    explanation: str
    restaurant_id: str | None = None


class RecommendationResponse(BaseModel):
    """API/orchestrator response for a recommendation request."""

    summary: str | None = None
    filters_applied: dict[str, Any] = Field(default_factory=dict)
    candidate_count: int = Field(default=0, ge=0)
    recommendations: list[Recommendation] = Field(default_factory=list)
    source: Literal["llm", "fallback", "empty"] = "empty"
    message: str | None = None
