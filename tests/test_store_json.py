"""JSON store (used by the Vercel deploy) matches the Parquet store semantics."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from restaurant_rec.data.ingest import save_processed_json
from restaurant_rec.data.store import RestaurantStore


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "id": "0123456789012345",  # numeric-looking id must stay a string
                "name": "Alpha Trattoria",
                "location": "Indiranagar",
                "cuisine": np.array(["Italian", "Pizza"], dtype=object),
                "cost_for_two": 1200.0,
                "budget_band": "medium",
                "rating": 4.5,
                "votes": 320,
                "address": "1 Main Rd",
                "extra": {"city": "Bangalore", "listed_in_city": None},
            },
            {
                "id": "9999999999999999",
                "name": "Beta Dhaba",
                "location": "Koramangala",
                "cuisine": np.array(["North Indian"], dtype=object),
                "cost_for_two": np.nan,
                "budget_band": None,
                "rating": np.nan,
                "votes": np.nan,
                "address": None,
                "extra": {"city": "Bangalore"},
            },
        ]
    )


def test_json_roundtrip_preserves_records(tmp_path) -> None:
    path = save_processed_json(_sample_df(), tmp_path / "restaurants.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw[1]["cost_for_two"] is None  # NaN -> null
    assert raw[0]["cuisine"] == ["Italian", "Pizza"]

    store = RestaurantStore.from_json(path)
    assert len(store) == 2
    assert store.frame["id"].tolist() == ["0123456789012345", "9999999999999999"]

    first, second = store.all_restaurants()
    assert first.id == "0123456789012345"
    assert first.cuisine == ["Italian", "Pizza"]
    assert first.cost_for_two == 1200.0
    assert second.cost_for_two is None
    assert second.rating is None
    assert second.votes is None
    assert second.address is None


def test_from_path_dispatches_on_suffix(tmp_path) -> None:
    json_path = save_processed_json(_sample_df(), tmp_path / "restaurants.json")
    parquet_path = tmp_path / "restaurants.parquet"
    _sample_df().to_parquet(parquet_path, index=False)

    assert len(RestaurantStore.from_path(json_path)) == 2
    assert len(RestaurantStore.from_path(parquet_path)) == 2


def test_from_json_missing_file_is_actionable(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="python -m restaurant_rec.data.ingest"):
        RestaurantStore.from_json(tmp_path / "nope.json")
