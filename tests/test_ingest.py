"""Phase 1: ingest normalization helpers."""

from __future__ import annotations

import pandas as pd

from restaurant_rec.data.ingest import (
    _fix_mojibake,
    _parse_cost,
    _parse_rating,
    _parse_votes,
    _split_cuisines,
    normalize_dataframe,
)


def test_parse_rating_variants() -> None:
    assert _parse_rating("4.1/5") == 4.1
    assert _parse_rating("NEW") is None
    assert _parse_rating("-") is None
    assert _parse_rating(None) is None


def test_parse_cost_variants() -> None:
    assert _parse_cost("800") == 800.0
    assert _parse_cost("1,200") == 1200.0
    assert _parse_cost("NA") is None


def test_parse_votes_with_commas() -> None:
    assert _parse_votes("2,556") == 2556
    assert _parse_votes(100) == 100


def test_split_cuisines() -> None:
    assert _split_cuisines("Italian, Chinese") == ["Italian", "Chinese"]
    assert _split_cuisines(None) == []


def test_fix_mojibake_nested_utf8() -> None:
    # Deeply nested mojibake as seen in the HF Zomato CSV (Santé / Café).
    garbled = (
        "SantÃÂÃÂÃÂÃÂÃÂÃÂÃÂÃÂÃÂÃÂÃÂÃÂ"
        "ÃÂÃÂÃÂÃÂ© Spa Cuisine"
    )
    assert _fix_mojibake(garbled) == "Santé Spa Cuisine"
    assert _fix_mojibake("Café Felix") == "Café Felix"
    assert _fix_mojibake("Plain Name") == "Plain Name"


def test_normalize_dataframe_assigns_bands_and_ids() -> None:
    raw = pd.DataFrame(
        [
            {
                "url": "http://example.com/a",
                "address": "1 Rd, Bangalore",
                "name": "Alpha",
                "rate": "4.0/5",
                "votes": 10,
                "location": "Koramangala",
                "rest_type": "Cafe",
                "cuisines": "Italian, Cafe",
                "approx_cost(for two people)": "500",
                "listed_in(city)": "Koramangala",
            },
            {
                "url": "http://example.com/b",
                "address": "2 Rd, Bangalore",
                "name": "Beta",
                "rate": "NEW",
                "votes": "1,000",
                "location": "Indiranagar",
                "rest_type": "Casual Dining",
                "cuisines": "Chinese",
                "approx_cost(for two people)": "1,500",
                "listed_in(city)": "Indiranagar",
            },
            {
                "url": "http://example.com/c",
                "address": "3 Rd, Bangalore",
                "name": "",  # dropped
                "rate": "3.0/5",
                "votes": 1,
                "location": "HSR",
                "rest_type": "Quick Bites",
                "cuisines": "South Indian",
                "approx_cost(for two people)": "200",
                "listed_in(city)": "HSR",
            },
        ]
    )
    processed, meta = normalize_dataframe(
        raw, budget_low_max=600, budget_med_max=1200
    )
    assert len(processed) == 2
    assert meta["budget_low_max"] == 600
    assert set(processed["budget_band"]) <= {"low", "medium", "high"}
    alpha = processed.loc[processed["name"] == "Alpha"].iloc[0]
    beta = processed.loc[processed["name"] == "Beta"].iloc[0]
    assert alpha["cuisine"] == ["Italian", "Cafe"]
    assert pd.isna(beta["rating"])
    assert beta["votes"] == 1000
    assert alpha["extra"]["city"] == "Bangalore"
