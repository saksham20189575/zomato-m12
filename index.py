"""Vercel entrypoint: serves the FastAPI app (JSON API + PlateMind UI at ``/``).

Local dev does not use this file; run ``uvicorn restaurant_rec.api.app:app``.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

# Prefer bundled serverless assets when env is unset (local .env can override).
os.environ.setdefault(
    "DATA_PATH", str(ROOT / "data" / "processed" / "restaurants.json")
)
os.environ.setdefault("UI_DIR", str(ROOT / "ui"))

from restaurant_rec.api.app import app  # noqa: E402

__all__ = ["app"]
