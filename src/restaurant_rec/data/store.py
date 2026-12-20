"""In-memory query interface over the processed restaurant store."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from restaurant_rec.config import Settings, get_settings
from restaurant_rec.models import BudgetBand, Restaurant

logger = logging.getLogger(__name__)

STORE_COLUMNS = [
    "id",
    "name",
    "location",
    "cuisine",
    "cost_for_two",
    "budget_band",
    "rating",
    "votes",
    "address",
    "extra",
]


class RestaurantStore:
    """Loads processed restaurant data once and serves restaurant records."""

    def __init__(self, df: pd.DataFrame) -> None:
        if df.empty:
            logger.warning("RestaurantStore initialized with empty dataframe")
        self._df = df.reset_index(drop=True)

    @classmethod
    def from_parquet(cls, path: Path | str) -> RestaurantStore:
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(
                f"Processed store not found at {path}. Run: "
                "python -m restaurant_rec.data.ingest"
            )
        try:
            df = pd.read_parquet(path)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Failed to read processed store at {path}: {exc}"
            ) from exc
        return cls(df)

    @classmethod
    def from_json(cls, path: Path | str) -> RestaurantStore:
        """Load the JSON export (list of records). Needs no pyarrow — used on Vercel."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(
                f"Processed store not found at {path}. Run: "
                "python -m restaurant_rec.data.ingest"
            )
        try:
            with path.open(encoding="utf-8") as fh:
                records = json.load(fh)
        except (OSError, ValueError) as exc:
            raise RuntimeError(
                f"Failed to read processed store at {path}: {exc}"
            ) from exc
        # Build columns from the schema (not dtype inference) so ids stay strings.
        return cls(pd.DataFrame.from_records(records, columns=STORE_COLUMNS))

    @classmethod
    def from_path(cls, path: Path | str) -> RestaurantStore:
        """Dispatch on file suffix: ``.json`` → JSON export, otherwise Parquet."""
        path = Path(path)
        if path.suffix.lower() == ".json":
            return cls.from_json(path)
        return cls.from_parquet(path)

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> RestaurantStore:
        settings = settings or get_settings()
        return cls.from_path(settings.data_path)

    @property
    def frame(self) -> pd.DataFrame:
        return self._df

    def __len__(self) -> int:
        return len(self._df)

    def all_restaurants(self) -> list[Restaurant]:
        return [self._row_to_restaurant(row) for row in self._df.to_dict(orient="records")]

    def get_by_ids(self, ids: list[str]) -> list[Restaurant]:
        id_set = set(ids)
        matched = self._df[self._df["id"].isin(id_set)]
        by_id = {
            row["id"]: self._row_to_restaurant(row)
            for row in matched.to_dict(orient="records")
        }
        return [by_id[i] for i in ids if i in by_id]

    def distinct_locations(self) -> list[str]:
        """All searchable location labels for UI suggestions.

        Includes neighborhood ``location``, plus ``extra.city`` and
        ``extra.listed_in_city`` so city-level queries (e.g. Bangalore) appear
        alongside areas.
        """
        values: set[str] = {
            str(v).strip()
            for v in self._df["location"].dropna().unique()
            if str(v).strip()
        }
        for extra in self._df["extra"].tolist():
            if not isinstance(extra, dict):
                continue
            for key in ("city", "listed_in_city"):
                raw = extra.get(key)
                if raw is None:
                    continue
                text = str(raw).strip()
                if text:
                    values.add(text)
        return sorted(values, key=str.casefold)

    def distinct_cuisines(self) -> list[str]:
        cuisines: set[str] = set()
        for items in self._df["cuisine"].tolist():
            cuisines.update(_as_str_list(items))
        return sorted(cuisines)

    @staticmethod
    def _row_to_restaurant(row: dict) -> Restaurant:
        band = row.get("budget_band")
        budget_band = BudgetBand(band) if band in {b.value for b in BudgetBand} else None
        cuisine = _as_str_list(row.get("cuisine"))
        extra = row.get("extra")
        if not isinstance(extra, dict):
            extra = {}
        address = _as_optional_text(row.get("address"))
        return Restaurant(
            id=str(row["id"]),
            name=str(row["name"]),
            location=str(row["location"]),
            cuisine=cuisine,
            cost_for_two=_as_optional_float(row.get("cost_for_two")),
            budget_band=budget_band,
            rating=_as_optional_float(row.get("rating")),
            votes=_as_optional_int(row.get("votes")),
            address=address,
            extra=extra,
        )


def _as_optional_text(value: object) -> str | None:
    """Missing values (None, NaN, blank) become None; never the string 'nan'."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text or None


def _as_str_list(value: object) -> list[str]:
    """Normalize cuisine-like values from Parquet (list / ndarray / None)."""
    if value is None:
        return []
    if isinstance(value, float) and pd.isna(value):
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    try:
        return [str(item) for item in list(value) if str(item).strip()]
    except TypeError:
        return []


def _as_optional_float(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_optional_int(value: object) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
