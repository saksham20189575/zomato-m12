"""Phase 1: hard filter and candidate-cap tests."""

from __future__ import annotations

import pandas as pd
import pytest

from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.integration.filter import filter_candidates
from restaurant_rec.models import BudgetBand, UserPreferences


def _store_from_rows(rows: list[dict]) -> RestaurantStore:
    df = pd.DataFrame(rows)
    return RestaurantStore(df)


def _base_row(**overrides: object) -> dict:
    row = {
        "id": "r1",
        "name": "Trattoria",
        "location": "Banashankari",
        "cuisine": ["Italian", "Cafe"],
        "cost_for_two": 800.0,
        "budget_band": "medium",
        "rating": 4.2,
        "votes": 100,
        "address": "1 Main Rd, Banashankari, Bangalore",
        "extra": {"city": "Bangalore", "listed_in_city": "Banashankari"},
    }
    row.update(overrides)
    return row


def test_case_insensitive_location_match() -> None:
    store = _store_from_rows([_base_row()])
    prefs = UserPreferences(
        location="banashankari",
        budget=BudgetBand.MEDIUM,
        min_rating=0.0,
    )
    assert len(filter_candidates(store, prefs, candidate_limit=10)) == 1


def test_city_level_bangalore_match() -> None:
    store = _store_from_rows([_base_row()])
    prefs = UserPreferences(
        location="Bangalore",
        budget=BudgetBand.MEDIUM,
        cuisine="Italian",
        min_rating=4.0,
    )
    assert len(filter_candidates(store, prefs, candidate_limit=10)) == 1


def test_missing_cuisine_preference_does_not_filter() -> None:
    store = _store_from_rows(
        [
            _base_row(id="a", cuisine=["Chinese"]),
            _base_row(id="b", name="Other", cuisine=["Italian"], rating=4.5, votes=50),
        ]
    )
    prefs = UserPreferences(
        location="Banashankari",
        budget=BudgetBand.MEDIUM,
        cuisine=None,
        min_rating=0.0,
    )
    results = filter_candidates(store, prefs, candidate_limit=10)
    assert {r.id for r in results} == {"a", "b"}


def test_null_ratings_excluded() -> None:
    store = _store_from_rows([_base_row(rating=None)])
    prefs = UserPreferences(
        location="Banashankari",
        budget=BudgetBand.MEDIUM,
        min_rating=0.0,
    )
    assert filter_candidates(store, prefs, candidate_limit=10) == []


def test_null_budget_band_excluded() -> None:
    store = _store_from_rows([_base_row(budget_band=None, cost_for_two=None)])
    prefs = UserPreferences(
        location="Banashankari",
        budget=BudgetBand.MEDIUM,
        min_rating=0.0,
    )
    assert filter_candidates(store, prefs, candidate_limit=10) == []


def test_zero_matches_returns_empty() -> None:
    store = _store_from_rows([_base_row()])
    prefs = UserPreferences(
        location="Delhi",
        budget=BudgetBand.MEDIUM,
        cuisine="Italian",
        min_rating=4.0,
    )
    assert filter_candidates(store, prefs, candidate_limit=10) == []


def test_candidate_cap_and_rating_sort() -> None:
    rows = [
        _base_row(id="low", name="A", rating=3.5, votes=10),
        _base_row(id="mid", name="B", rating=4.0, votes=10),
        _base_row(id="high", name="C", rating=4.8, votes=10),
        _base_row(id="high2", name="D", rating=4.8, votes=200),
    ]
    store = _store_from_rows(rows)
    prefs = UserPreferences(
        location="Banashankari",
        budget=BudgetBand.MEDIUM,
        min_rating=0.0,
    )
    results = filter_candidates(store, prefs, candidate_limit=2)
    assert [r.id for r in results] == ["high2", "high"]


def test_cuisine_token_match() -> None:
    store = _store_from_rows([_base_row(cuisine=["North Indian", "Chinese"])])
    prefs = UserPreferences(
        location="Banashankari",
        budget=BudgetBand.MEDIUM,
        cuisine="north indian",
        min_rating=0.0,
    )
    assert len(filter_candidates(store, prefs, candidate_limit=5)) == 1


def test_invalid_candidate_limit() -> None:
    store = _store_from_rows([_base_row()])
    prefs = UserPreferences(location="Banashankari", budget=BudgetBand.MEDIUM)
    with pytest.raises(ValueError):
        filter_candidates(store, prefs, candidate_limit=0)


def test_cuisine_numpy_array_from_parquet_roundtrip(tmp_path) -> None:
    """Parquet may reload list columns as ndarray — filters must still match."""
    import numpy as np

    path = tmp_path / "sample.parquet"
    df = pd.DataFrame([_base_row(cuisine=np.array(["Italian", "Cafe"], dtype=object))])
    df.to_parquet(path, index=False)
    store = RestaurantStore.from_parquet(path)
    prefs = UserPreferences(
        location="Bangalore",
        budget=BudgetBand.MEDIUM,
        cuisine="Italian",
        min_rating=4.0,
    )
    results = filter_candidates(store, prefs, candidate_limit=5)
    assert len(results) == 1
    assert results[0].cuisine == ["Italian", "Cafe"]

