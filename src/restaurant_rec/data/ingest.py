"""Load and preprocess the Hugging Face Zomato dataset."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from restaurant_rec.config import Settings, get_settings
from restaurant_rec.models import BudgetBand

logger = logging.getLogger(__name__)

HF_DATASET_ID = "ManikaSaini/zomato-restaurant-recommendation"
HF_CSV_URL = (
    "https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation"
    "/resolve/main/zomato.csv"
)

# Keep payload small — skip reviews_list / menu_item / etc.
SOURCE_COLUMNS = [
    "url",
    "address",
    "name",
    "rate",
    "votes",
    "location",
    "rest_type",
    "cuisines",
    "approx_cost(for two people)",
    "listed_in(city)",
]

COST_COL = "approx_cost(for two people)"
_CURRENCY_RE = re.compile(r"[₹$€£,\s]")
# Source CSV has UTF-8 text that was mis-decoded as Latin-1 and re-encoded
# repeatedly (e.g. "Santé" → "SantÃÂ©" → deeper nesting).
_MOJIBAKE_MARKERS = ("Ã", "Â")


def _fix_mojibake(value: object) -> str:
    """Undo repeated UTF-8→Latin-1 mojibake; leave clean text unchanged."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value)
    if not any(marker in text for marker in _MOJIBAKE_MARKERS):
        return text
    prev = text
    for _ in range(12):
        try:
            fixed = prev.encode("latin-1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            break
        if fixed == prev:
            break
        prev = fixed
    return prev


def _stable_id(name: str, address: str, location: str) -> str:
    payload = f"{name.strip().casefold()}|{address.strip().casefold()}|{location.strip().casefold()}"
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _parse_rating(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text in {"-", "NEW", "new"}:
        return None
    # Formats: "4.1/5", "4.1 /5", "4.1"
    match = re.match(r"^(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    rating = float(match.group(1))
    if rating > 5:
        # Unexpected scale — treat as invalid for MVP 0–5 contract
        return None
    return rating


def _parse_cost(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = _CURRENCY_RE.sub("", str(value)).strip()
    if not text or text.upper() in {"NA", "N/A", "NONE", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_votes(value: object) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)) and not pd.isna(value):
        return int(value)
    text = str(value).replace(",", "").strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _split_cuisines(value: object) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    text = str(value).strip()
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def _assign_budget_bands(
    costs: pd.Series,
    *,
    low_max: float | None,
    med_max: float | None,
) -> tuple[pd.Series, float | None, float | None]:
    """Return budget_band series plus the thresholds used."""
    valid = costs.dropna()
    if valid.empty:
        return pd.Series([None] * len(costs), index=costs.index), None, None

    if low_max is None or med_max is None:
        # Degenerate: all costs identical → single threshold pair still works
        p33 = float(valid.quantile(1 / 3))
        p66 = float(valid.quantile(2 / 3))
        if p33 == p66:
            # Spread slightly so banding does not collapse oddly
            low_max = p33
            med_max = p66
        else:
            low_max = low_max if low_max is not None else p33
            med_max = med_max if med_max is not None else p66

    assert low_max is not None and med_max is not None

    def band(cost: float | None) -> str | None:
        if cost is None or (isinstance(cost, float) and pd.isna(cost)):
            return None
        if cost <= low_max:
            return BudgetBand.LOW.value
        if cost <= med_max:
            return BudgetBand.MEDIUM.value
        return BudgetBand.HIGH.value

    return costs.map(band), float(low_max), float(med_max)


def load_raw_dataframe(
    *,
    csv_url: str = HF_CSV_URL,
    cache_dir: Path | None = None,
) -> pd.DataFrame:
    """Load source CSV (network or local cache under data/raw)."""
    cache_dir = cache_dir or Path("data/raw")
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / "zomato.csv"

    if cache_path.exists() and cache_path.stat().st_size > 0:
        logger.info("Loading cached CSV from %s", cache_path)
        return pd.read_csv(cache_path, usecols=lambda c: c in SOURCE_COLUMNS)

    logger.info("Downloading dataset CSV from Hugging Face…")
    try:
        df = pd.read_csv(csv_url, usecols=lambda c: c in SOURCE_COLUMNS)
    except Exception as exc:  # noqa: BLE001 — surface actionable ingest error
        raise RuntimeError(
            f"Failed to download {HF_DATASET_ID}. "
            f"Place zomato.csv under {cache_dir} and retry. Underlying error: {exc}"
        ) from exc

    # Persist only the slim columns we use
    df.to_csv(cache_path, index=False)
    logger.info("Cached slim CSV at %s (%d rows)", cache_path, len(df))
    return df


def normalize_dataframe(
    raw: pd.DataFrame,
    *,
    budget_low_max: float | None = None,
    budget_med_max: float | None = None,
) -> tuple[pd.DataFrame, dict[str, float | None]]:
    """Map raw Zomato columns into the canonical processed schema."""
    required = {"name", "location", "address", "rate", "votes", "cuisines", COST_COL}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"Dataset missing required columns: {sorted(missing)}")

    df = pd.DataFrame()
    df["name"] = raw["name"].map(_fix_mojibake).str.strip()
    df["location"] = raw["location"].map(_fix_mojibake).str.strip()
    df["address"] = raw["address"].map(_fix_mojibake).str.strip()
    df["cuisine"] = raw["cuisines"].map(_fix_mojibake).map(_split_cuisines)
    df["cost_for_two"] = raw[COST_COL].map(_parse_cost)
    df["rating"] = raw["rate"].map(_parse_rating)
    df["votes"] = raw["votes"].map(_parse_votes)

    listed = (
        raw["listed_in(city)"].fillna("").astype(str).str.strip()
        if "listed_in(city)" in raw.columns
        else pd.Series([""] * len(raw))
    )
    rest_type = (
        raw["rest_type"].fillna("").astype(str).str.strip()
        if "rest_type" in raw.columns
        else pd.Series([""] * len(raw))
    )
    url = (
        raw["url"].fillna("").astype(str).str.strip()
        if "url" in raw.columns
        else pd.Series([""] * len(raw))
    )

    # Drop unusable rows
    before = len(df)
    df = df[df["name"].astype(bool)]
    df = df[df["location"].astype(bool)]
    dropped = before - len(df)
    if dropped:
        logger.info("Dropped %d rows with blank name/location", dropped)

    bands, used_low, used_med = _assign_budget_bands(
        df["cost_for_two"],
        low_max=budget_low_max,
        med_max=budget_med_max,
    )
    df["budget_band"] = bands

    # Align helper series to filtered index
    listed = listed.loc[df.index]
    rest_type = rest_type.loc[df.index]
    url = url.loc[df.index]

    df["id"] = [
        _stable_id(n, a, loc)
        for n, a, loc in zip(df["name"], df["address"], df["location"], strict=True)
    ]

    df["extra"] = [
        {
            "city": "Bangalore",
            "listed_in_city": lc or None,
            "rest_type": rt or None,
            "url": u or None,
        }
        for lc, rt, u in zip(listed, rest_type, url, strict=True)
    ]

    # Source lists the same venue under multiple categories — keep best-voted row
    before_dedupe = len(df)
    df = df.sort_values(
        by=["votes", "rating"],
        ascending=[False, False],
        kind="mergesort",
        na_position="last",
    )
    df = df.drop_duplicates(subset=["id"], keep="first")
    deduped = before_dedupe - len(df)
    if deduped:
        logger.info("Deduped %d duplicate restaurant rows by id", deduped)

    # Column order for parquet
    df = df[
        [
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
    ].reset_index(drop=True)

    meta = {"budget_low_max": used_low, "budget_med_max": used_med}
    return df, meta


def save_processed(df: pd.DataFrame, path: Path) -> Path:
    """Atomically write processed Parquet."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)
    logger.info("Wrote processed store to %s (%d rows)", path, len(df))
    return path


def _jsonable(value: object) -> object:
    """Convert numpy/pandas values to plain JSON types (NaN → null)."""
    if isinstance(value, np.generic):
        value = value.item()
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    return value


def save_processed_json(df: pd.DataFrame, path: Path) -> Path:
    """Atomically write the processed store as a JSON list of records.

    Used by the serverless deploy, which avoids pyarrow/pandas Parquet IO.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {k: _jsonable(v) for k, v in row.items()}
        for row in df.to_dict(orient="records")
    ]
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(path)
    logger.info("Wrote JSON store to %s (%d rows)", path, len(records))
    return path


def ingest(
    *,
    settings: Settings | None = None,
    force_download: bool = False,
    csv_url: str = HF_CSV_URL,
) -> Path:
    """Full ingest pipeline: load → normalize → persist. Returns processed path."""
    settings = settings or get_settings()
    cache_dir = Path("data/raw")
    if force_download:
        cache_path = cache_dir / "zomato.csv"
        if cache_path.exists():
            cache_path.unlink()

    raw = load_raw_dataframe(csv_url=csv_url, cache_dir=cache_dir)
    processed, meta = normalize_dataframe(
        raw,
        budget_low_max=settings.budget_low_max,
        budget_med_max=settings.budget_med_max,
    )
    logger.info(
        "Budget thresholds used: low_max=%s med_max=%s",
        meta["budget_low_max"],
        meta["budget_med_max"],
    )
    out = save_processed(processed, settings.data_path)
    save_processed_json(processed, settings.data_path.with_suffix(".json"))
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    path = ingest()
    print(f"Processed store written to {path}")


if __name__ == "__main__":
    main()
