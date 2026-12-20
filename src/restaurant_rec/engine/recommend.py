"""Recommendation orchestration: filter → prompt → Groq → parse (+ fallback)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from restaurant_rec.config import Settings, get_settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import ChatCompleter, LLMClient, LLMError
from restaurant_rec.engine.prompts import build_messages
from restaurant_rec.integration.filter import filter_candidates, filters_applied_dict
from restaurant_rec.models import Recommendation, RecommendationResponse, Restaurant, UserPreferences

logger = logging.getLogger(__name__)

_FENCE_RE = re.compile(
    r"^```(?:json)?\s*(.*?)\s*```$",
    re.IGNORECASE | re.DOTALL,
)
_DEFAULT_EXPLANATION = "Strong match based on rating and your hard filters."
_MAX_EXPLANATION_LEN = 500


class LLMRecommendationItem(BaseModel):
    restaurant_id: str
    rank: int | None = None
    explanation: str = ""

    @field_validator("restaurant_id")
    @classmethod
    def _id_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("restaurant_id must not be blank")
        return stripped

    @field_validator("explanation", mode="before")
    @classmethod
    def _coerce_explanation(cls, value: object) -> str:
        if value is None:
            return ""
        return str(value).strip()


class LLMRankResponse(BaseModel):
    summary: str | None = None
    recommendations: list[LLMRecommendationItem] = Field(default_factory=list)

    @field_validator("summary", mode="before")
    @classmethod
    def _blank_summary_to_none(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None


def extract_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating markdown fences / prose."""
    cleaned = text.strip()
    fence = _FENCE_RE.match(cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("No JSON object found in LLM output") from None
        data = json.loads(cleaned[start : end + 1])

    if not isinstance(data, dict):
        raise ValueError("LLM JSON root must be an object")
    return data


def parse_llm_rank_response(text: str) -> LLMRankResponse:
    """Validate the LLM JSON payload."""
    raw = extract_json_object(text)
    return LLMRankResponse.model_validate(raw)


def _truncate_explanation(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return _DEFAULT_EXPLANATION
    if len(stripped) <= _MAX_EXPLANATION_LEN:
        return stripped
    return stripped[: _MAX_EXPLANATION_LEN - 1].rstrip() + "…"


def join_recommendations(
    parsed: LLMRankResponse,
    candidates: list[Restaurant],
    *,
    top_n: int,
) -> list[Recommendation]:
    """Join LLM ranks to restaurant records; drop hallucinations and duplicates."""
    by_id = {r.id: r for r in candidates}
    seen: set[str] = set()
    ordered: list[tuple[Restaurant, str]] = []

    # Prefer LLM order; if ranks present, sort by rank then original order
    indexed = list(enumerate(parsed.recommendations))
    indexed.sort(
        key=lambda pair: (
            pair[1].rank if pair[1].rank is not None else 10**9,
            pair[0],
        )
    )

    for _, item in indexed:
        rid = item.restaurant_id
        if rid in seen or rid not in by_id:
            continue
        seen.add(rid)
        ordered.append((by_id[rid], _truncate_explanation(item.explanation)))
        if len(ordered) >= top_n:
            break

    return [
        Recommendation(
            rank=i,
            name=restaurant.name,
            cuisine=list(restaurant.cuisine),
            rating=restaurant.rating,
            estimated_cost=restaurant.cost_for_two,
            budget_band=restaurant.budget_band,
            explanation=explanation,
            restaurant_id=restaurant.id,
        )
        for i, (restaurant, explanation) in enumerate(ordered, start=1)
    ]


def fallback_recommendations(
    candidates: list[Restaurant],
    *,
    top_n: int,
) -> list[Recommendation]:
    """Deterministic ranking by existing candidate order (rating/votes)."""
    selected = candidates[:top_n]
    results: list[Recommendation] = []
    for i, restaurant in enumerate(selected, start=1):
        rating_bit = (
            f"rating {restaurant.rating}"
            if restaurant.rating is not None
            else "available filters"
        )
        explanation = (
            f"Fallback pick based on {rating_bit} and votes among filtered candidates."
        )
        results.append(
            Recommendation(
                rank=i,
                name=restaurant.name,
                cuisine=list(restaurant.cuisine),
                rating=restaurant.rating,
                estimated_cost=restaurant.cost_for_two,
                budget_band=restaurant.budget_band,
                explanation=explanation,
                restaurant_id=restaurant.id,
            )
        )
    return results


def _empty_response(
    preferences: UserPreferences,
    *,
    message: str,
) -> RecommendationResponse:
    return RecommendationResponse(
        summary=None,
        filters_applied=filters_applied_dict(preferences),
        candidate_count=0,
        recommendations=[],
        source="empty",
        message=message,
    )


def _fallback_response(
    preferences: UserPreferences,
    candidates: list[Restaurant],
    *,
    top_n: int,
    message: str | None = None,
) -> RecommendationResponse:
    return RecommendationResponse(
        summary="Ranked by rating and votes (LLM unavailable or invalid response).",
        filters_applied=filters_applied_dict(preferences),
        candidate_count=len(candidates),
        recommendations=fallback_recommendations(candidates, top_n=top_n),
        source="fallback",
        message=message,
    )


def _call_llm_with_retries(
    client: ChatCompleter,
    messages: list[dict[str, str]],
    *,
    max_retries: int,
) -> str:
    attempts = max_retries + 1
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return client.complete(messages)
        except LLMError as exc:
            last_error = exc
            logger.warning(
                "LLM attempt %s/%s failed: %s",
                attempt + 1,
                attempts,
                exc,
            )
    assert last_error is not None
    raise last_error


def recommend(
    store: RestaurantStore,
    preferences: UserPreferences,
    *,
    settings: Settings | None = None,
    llm_client: ChatCompleter | None = None,
    force_fallback: bool = False,
) -> RecommendationResponse:
    """Run the full recommendation pipeline (callable without HTTP)."""
    settings = settings or get_settings()
    candidates = filter_candidates(
        store,
        preferences,
        candidate_limit=settings.candidate_limit,
    )

    if not candidates:
        return _empty_response(
            preferences,
            message="No restaurants matched the given filters.",
        )

    if force_fallback:
        return _fallback_response(
            preferences,
            candidates,
            top_n=settings.top_n,
            message="Forced fallback ranking.",
        )

    client = llm_client or LLMClient(settings)
    messages = build_messages(
        preferences,
        candidates,
        top_n=settings.top_n,
        additional_max_length=settings.additional_max_length,
    )

    try:
        raw = _call_llm_with_retries(
            client,
            messages,
            max_retries=settings.llm_max_retries,
        )
        parsed = parse_llm_rank_response(raw)
        joined = join_recommendations(parsed, candidates, top_n=settings.top_n)
        if not joined:
            return _fallback_response(
                preferences,
                candidates,
                top_n=settings.top_n,
                message="LLM returned no valid restaurant IDs; used fallback ranking.",
            )
        return RecommendationResponse(
            summary=parsed.summary,
            filters_applied=filters_applied_dict(preferences),
            candidate_count=len(candidates),
            recommendations=joined,
            source="llm",
            message=None,
        )
    except (LLMError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        logger.warning("Falling back after LLM/parse failure: %s", type(exc).__name__)
        return _fallback_response(
            preferences,
            candidates,
            top_n=settings.top_n,
            message=f"LLM unavailable ({type(exc).__name__}); used fallback ranking.",
        )
