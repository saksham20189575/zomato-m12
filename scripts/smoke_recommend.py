#!/usr/bin/env python3
"""Phase 2 smoke test: live Groq recommend + forced fallback.

Usage:
  # Forced fallback (no LLM call)
  python scripts/smoke_recommend.py --force-fallback

  # Live Groq call (requires LLM_API_KEY or GROQ_API_KEY)
  python scripts/smoke_recommend.py --location Bangalore --cuisine Italian --budget medium
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from restaurant_rec.config import get_settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.recommend import recommend
from restaurant_rec.models import BudgetBand, UserPreferences


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-test recommendation core")
    parser.add_argument("--location", default="Bangalore")
    parser.add_argument("--budget", default="medium", choices=[b.value for b in BudgetBand])
    parser.add_argument("--cuisine", default="Italian")
    parser.add_argument("--min-rating", type=float, default=4.0)
    parser.add_argument("--additional", default="family-friendly")
    parser.add_argument(
        "--force-fallback",
        action="store_true",
        help="Skip Groq and return heuristic rankings",
    )
    args = parser.parse_args()

    settings = get_settings()
    store = RestaurantStore.from_settings(settings)
    prefs = UserPreferences(
        location=args.location,
        budget=BudgetBand(args.budget),
        cuisine=args.cuisine,
        min_rating=args.min_rating,
        additional=args.additional,
    )

    if not args.force_fallback and not settings.llm_api_key:
        print(
            "No LLM_API_KEY/GROQ_API_KEY set — will fall back if Groq is attempted.\n"
            "Use --force-fallback to demo heuristic ranking without a key.",
            file=sys.stderr,
        )

    response = recommend(
        store,
        prefs,
        settings=settings,
        force_fallback=args.force_fallback,
    )

    print(
        json.dumps(
            response.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        )
    )
    print(
        f"\n# source={response.source} candidates={response.candidate_count} "
        f"recs={len(response.recommendations)}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
