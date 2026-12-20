#!/usr/bin/env python3
"""Manual verification for Phase 1 filters.

Usage:
  python scripts/verify_filters.py
  python scripts/verify_filters.py --location Banashankari --cuisine Italian --budget medium
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running without install when needed
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from restaurant_rec.config import get_settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.integration.filter import filter_candidates, filters_applied_dict
from restaurant_rec.models import BudgetBand, UserPreferences


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify restaurant hard filters")
    parser.add_argument("--location", default="Bangalore")
    parser.add_argument("--budget", default="medium", choices=[b.value for b in BudgetBand])
    parser.add_argument("--cuisine", default="Italian")
    parser.add_argument("--min-rating", type=float, default=4.0)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    settings = get_settings()
    store = RestaurantStore.from_settings(settings)
    prefs = UserPreferences(
        location=args.location,
        budget=BudgetBand(args.budget),
        cuisine=args.cuisine,
        min_rating=args.min_rating,
    )
    limit = args.limit or settings.candidate_limit
    candidates = filter_candidates(store, prefs, candidate_limit=limit)

    print(f"Store size: {len(store)}")
    print(f"Filters: {filters_applied_dict(prefs)}")
    print(f"Candidate limit: {limit}")
    print(f"Candidates returned: {len(candidates)}")
    print("-" * 60)
    for i, r in enumerate(candidates[:10], start=1):
        print(
            f"{i}. {r.name} | {r.location} | {', '.join(r.cuisine)} | "
            f"rating={r.rating} | cost={r.cost_for_two} | band={r.budget_band}"
        )
    if not candidates:
        print("(no matches)")


if __name__ == "__main__":
    main()
