"""Hard filters and candidate capping for recommendation candidates."""

from __future__ import annotations

import pandas as pd

from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.models import BudgetBand, Restaurant, UserPreferences


def _location_mask(df: pd.DataFrame, needle: str) -> pd.Series:
    needle_cf = needle.casefold()

    loc = df["location"].fillna("").astype(str).str.casefold()
    addr = df["address"].fillna("").astype(str).str.casefold()

    def city_fields(extra: object) -> str:
        if not isinstance(extra, dict):
            return ""
        city = str(extra.get("city") or "")
        listed = str(extra.get("listed_in_city") or "")
        return f"{city} {listed}".casefold()

    cities = df["extra"].map(city_fields)
    combined = loc + " " + addr + " " + cities
    # Prefer contains either way for short neighborhood vs city queries
    return combined.str.contains(needle_cf, regex=False) | loc.map(
        lambda v: bool(v) and (v in needle_cf)
    )


def _cuisine_mask(df: pd.DataFrame, cuisine: str) -> pd.Series:
    want = cuisine.casefold()

    def matches(items: object) -> bool:
        if items is None or (isinstance(items, float) and pd.isna(items)):
            return False
        try:
            values = list(items)
        except TypeError:
            return False
        for item in values:
            token = str(item).casefold()
            if want == token:
                return True
            if len(want) >= 3 and (want in token or token in want):
                return True
        return False

    return df["cuisine"].map(matches)


def filter_candidates(
    store: RestaurantStore,
    preferences: UserPreferences,
    *,
    candidate_limit: int = 20,
) -> list[Restaurant]:
    """Apply hard filters, sort by rating/votes, and cap at ``candidate_limit``.

    Returns an empty list when nothing matches (caller must not invoke the LLM).
    """
    if candidate_limit < 1:
        raise ValueError("candidate_limit must be >= 1")

    df = store.frame
    if df.empty:
        return []

    mask = _location_mask(df, preferences.location)
    mask &= df["budget_band"].fillna("").astype(str) == preferences.budget.value

    if preferences.cuisine:
        mask &= _cuisine_mask(df, preferences.cuisine)

    # Null ratings always excluded from recommendation candidates
    mask &= df["rating"].notna()
    mask &= df["rating"] >= preferences.min_rating

    filtered = df.loc[mask].copy()
    if filtered.empty:
        return []

    filtered["_rating_sort"] = filtered["rating"].fillna(-1.0)
    filtered["_votes_sort"] = filtered["votes"].fillna(-1).astype(int)
    filtered = filtered.sort_values(
        by=["_rating_sort", "_votes_sort", "name", "id"],
        ascending=[False, False, True, True],
        kind="mergesort",
    ).head(candidate_limit)

    return [
        RestaurantStore._row_to_restaurant(row)
        for row in filtered.drop(columns=["_rating_sort", "_votes_sort"]).to_dict(
            orient="records"
        )
    ]


def filters_applied_dict(preferences: UserPreferences) -> dict:
    return {
        "location": preferences.location,
        "budget": preferences.budget.value
        if isinstance(preferences.budget, BudgetBand)
        else preferences.budget,
        "cuisine": preferences.cuisine,
        "min_rating": preferences.min_rating,
    }
