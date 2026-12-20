# AI-Powered Restaurant Recommendation System

Zomato-inspired restaurant recommendations using structured data + an LLM.

See docs for product and build context:

- [Problem statement](docs/problemStatement.md)
- [Architecture](docs/architecture.md)
- [Implementation plan](docs/implementation-plan.md)
- [Edge cases](docs/edge-case.md)
- [Vercel deployment](docs/deployment-plan.md)

## Requirements

- Python 3.11+

## Install

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Copy environment defaults:

```bash
cp .env.example .env
# Edit .env and set LLM_API_KEY (or GROQ_API_KEY) for live Groq calls
```

## Phase 1 — ingest data & verify filters

```bash
# Download (cached under data/raw) + write data/processed/restaurants.parquet
python -m restaurant_rec.data.ingest

# Sample filter check (Bangalore + Italian + medium budget)
python scripts/verify_filters.py --location Bangalore --cuisine Italian --budget medium --min-rating 4.0

pytest tests/test_config.py tests/test_ingest.py tests/test_filter.py -q
```

Column mapping notes: [docs/data-mapping.md](docs/data-mapping.md).

## Phase 2 — recommendation core (Groq)

```bash
# Unit tests (mocked LLM — no API key required)
pytest tests/test_prompts.py tests/test_config.py -q

# Forced fallback smoke (no Groq call)
python scripts/smoke_recommend.py --force-fallback

# Live Groq smoke (requires LLM_API_KEY or GROQ_API_KEY in .env)
python scripts/smoke_recommend.py --location Bangalore --cuisine Italian --budget medium
```

## Phase 3 — API

```bash
# Run API (requires data/processed/restaurants.parquet)
uvicorn restaurant_rec.api.app:app --reload --port 8000

# OpenAPI docs: http://127.0.0.1:8000/docs
curl -s http://127.0.0.1:8000/api/health
curl -s -X POST http://127.0.0.1:8000/api/recommend \
  -H 'Content-Type: application/json' \
  -d '{"location":"Bangalore","budget":"medium","cuisine":"Italian","min_rating":4.0}'

# API tests (mocked LLM — no live key required)
pytest tests/test_api.py -q
```

## Phase 4 — UI (PlateMind)

The dark-theme frontend lives at `ui/index.html` (from the Stitch design in
`stitch_platemind_ai_dining_interface/`) and is served by the API at `/`.

```bash
# Requires data/processed/restaurants.parquet
uvicorn restaurant_rec.api.app:app --reload --port 8000
# Open http://127.0.0.1:8000/
```

The form loads cities/cuisines from `/api/meta/*`, submits to `POST /api/recommend`,
and shows summary + per-restaurant name, cuisine, rating, estimated cost, and
explanation. Empty matches and `source=fallback` use the PlateMind banners.

To point a separately hosted copy of the HTML at another API origin:

```text
http://127.0.0.1:8000/?api=http://127.0.0.1:8000
```

## Deploy (Vercel)

The production surface is one Python Vercel Function (`index.py`) serving FastAPI + PlateMind UI. Config: `vercel.json`, `.python-version`, `.vercelignore`. Full steps: [docs/deployment-plan.md](docs/deployment-plan.md).

```bash
# Refresh the JSON store shipped with the function (after dataset changes)
pip install -e ".[ingest]"
python -m restaurant_rec.data.ingest

# Preview, then production (set LLM_API_KEY in the Vercel project first)
npx vercel
npx vercel --prod
```

Smoke the same asset path Vercel uses:

```bash
DATA_PATH=data/processed/restaurants.json UI_DIR=ui \
  uvicorn restaurant_rec.api.app:app --port 8000
curl -s http://127.0.0.1:8000/api/health
```

## Project layout

```text
index.py              # Vercel ASGI entrypoint
vercel.json           # function includes / maxDuration
src/restaurant_rec/   # core package
scripts/              # verification helpers
ui/                   # PlateMind HTML UI (+ legacy Streamlit stub)
data/raw|processed/   # dataset cache + store (JSON tracked for Vercel)
tests/                # unit / API tests
docs/                 # planning docs
stitch_platemind_ai_dining_interface/  # Stitch design source
```

## Status

Phases 0–4 complete (scaffolding, data, Groq engine, FastAPI, PlateMind UI). Vercel deploy wiring ready — see [deployment plan](docs/deployment-plan.md). Next: Phase 5 — hardening.
