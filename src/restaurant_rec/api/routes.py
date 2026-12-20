"""API routes: health, meta, recommend."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from restaurant_rec.api.deps import get_llm_client, get_settings_dep, get_store
from restaurant_rec.config import Settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import ChatCompleter
from restaurant_rec.engine.recommend import recommend
from restaurant_rec.models import RecommendationResponse, UserPreferences

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


class HealthResponse(BaseModel):
    status: str
    store_loaded: bool
    restaurant_count: int = 0


class CitiesResponse(BaseModel):
    cities: list[str] = Field(default_factory=list)


class CuisinesResponse(BaseModel):
    cuisines: list[str] = Field(default_factory=list)


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    store = getattr(request.app.state, "store", None)
    if store is None:
        return HealthResponse(status="degraded", store_loaded=False, restaurant_count=0)
    return HealthResponse(
        status="ok",
        store_loaded=True,
        restaurant_count=len(store),
    )


@router.get("/meta/cities", response_model=CitiesResponse)
def meta_cities(store: RestaurantStore = Depends(get_store)) -> CitiesResponse:
    return CitiesResponse(cities=store.distinct_locations())


@router.get("/meta/cuisines", response_model=CuisinesResponse)
def meta_cuisines(store: RestaurantStore = Depends(get_store)) -> CuisinesResponse:
    return CuisinesResponse(cuisines=store.distinct_cuisines())


@router.post("/recommend", response_model=RecommendationResponse)
def post_recommend(
    preferences: UserPreferences,
    store: RestaurantStore = Depends(get_store),
    settings: Settings = Depends(get_settings_dep),
    llm_client: ChatCompleter | None = Depends(get_llm_client),
) -> RecommendationResponse:
    """Rank restaurants for the given preferences (LLM or fallback)."""
    try:
        return recommend(
            store,
            preferences,
            settings=settings,
            llm_client=llm_client,
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unexpected error in /api/recommend")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while generating recommendations.",
        ) from None
