"""FastAPI dependencies for settings, store, and optional LLM client."""

from __future__ import annotations

from fastapi import Request

from restaurant_rec.config import Settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import ChatCompleter


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_store(request: Request) -> RestaurantStore:
    store = getattr(request.app.state, "store", None)
    if store is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=503,
            detail="Restaurant store is not loaded.",
        )
    return store


def get_llm_client(request: Request) -> ChatCompleter | None:
    """Optional injected client (tests); ``None`` uses the real Groq client."""
    return getattr(request.app.state, "llm_client", None)
