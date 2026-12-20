# Deployment Plan: Vercel

Deploy PlateMind (FastAPI + static UI) as a single Python Vercel Function.

Official references: [Deploy a FastAPI App on Vercel](https://vercel.com/docs/frameworks/backend/fastapi), [Python runtime](https://vercel.com/docs/functions/runtimes/python).

---

## 1. What gets deployed

| Piece | Path | Role on Vercel |
| --- | --- | --- |
| Entrypoint | `index.py` | Exports FastAPI `app`; sets `DATA_PATH` to the JSON store |
| API + UI | `src/restaurant_rec/`, `ui/` | Routes under `/api/*`; PlateMind HTML at `/` |
| Restaurant store | `data/processed/restaurants.json` | Bundled into the function (no Parquet / pyarrow) |
| Config | `vercel.json`, `pyproject.toml` | Include files + runtime deps |

Local `uvicorn restaurant_rec.api.app:app` is unchanged. Vercel does **not** use that command; it loads `app` from `index.py`.

```mermaid
flowchart LR
  Browser --> VercelFn["Vercel Function: index.py"]
  VercelFn --> FastAPI["restaurant_rec.api.app"]
  FastAPI --> UI["ui/index.html"]
  FastAPI --> API["/api/health, /meta/*, /recommend"]
  API --> Store["restaurants.json in memory"]
  API --> Groq["Groq Chat Completions"]
```

---

## 2. Pre-deploy checklist

Do these from the repo root before the first production deploy (and after any ingest that changes the dataset).

1. **Refresh the JSON store** (Parquet alone is not enough for Vercel):

   ```bash
   pip install -e ".[ingest]"
   python -m restaurant_rec.data.ingest
   ```

   Confirm `data/processed/restaurants.json` exists (~9 MB today). Ingest also writes `.parquet` for local/dev; only the JSON file is git-tracked and bundled.

2. **Commit deploy artifacts** that must ship with the function:

   - `index.py`
   - `vercel.json`
   - `data/processed/restaurants.json` (allowed by `.gitignore` exception)
   - `ui/index.html` (+ any UI assets under `ui/`)
   - `src/restaurant_rec/**`
   - `pyproject.toml`

3. **Smoke locally with the JSON path** (mirrors production):

   ```bash
   DATA_PATH=data/processed/restaurants.json \
     uvicorn restaurant_rec.api.app:app --port 8000
   curl -s http://127.0.0.1:8000/api/health
   ```

4. **Have a Groq key ready** — set as `LLM_API_KEY` (or `GROQ_API_KEY`) in the Vercel project. Without it, recommend still works via deterministic fallback, but explanations will not use the LLM.

---

## 3. Environment variables (Vercel project)

Set these under **Project → Settings → Environment Variables** (Production at minimum; Preview if you want preview deploys to call Groq).

| Variable | Required | Notes |
| --- | --- | --- |
| `LLM_API_KEY` | Recommended | Groq key; alias `GROQ_API_KEY` also works |
| `LLM_BASE_URL` | No | Default `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | No | Default `openai/gpt-oss-120b` |
| `LLM_TIMEOUT_SECONDS` | No | Default `30` — keep ≤ function `maxDuration` |
| `LLM_MAX_RETRIES` | No | Default `1` |
| `CANDIDATE_LIMIT` / `TOP_N` | No | Defaults `20` / `5` |
| `ADDITIONAL_MAX_LENGTH` | No | Default `500` |
| `BUDGET_LOW_MAX` / `BUDGET_MED_MAX` | No | Optional cost-band overrides |
| `DATA_PATH` | No | `index.py` already defaults to the bundled JSON path |

Do **not** commit `.env`. Do **not** set `API_BASE_URL` for the hosted UI — the browser calls same-origin `/api/*`.

---

## 4. Vercel config (in repo)

`vercel.json`:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "functions": {
    "index.py": {
      "maxDuration": 60,
      "includeFiles": "{src/**,ui/**,data/processed/restaurants.json}",
      "excludeFiles": "{tests/**,scripts/**,docs/**,stitch_*/**,data/raw/**,**/*.parquet,.venv/**}"
    }
  }
}
```

Also present:

- `.python-version` → `3.12` (matches Vercel’s supported default range; project requires `>=3.11`)
- `.vercelignore` → keeps raw data, design source, tests, and local venvs out of the upload
- `index.py` → sets `DATA_PATH` / `UI_DIR` to the bundled JSON store and `ui/`
- `pyproject.toml` → lean runtime deps (`fastapi`, `pandas`, `openai`, …); `pyarrow`, Streamlit, and `uvicorn` are extras only

---

## 5. Deploy steps

### Option A — Vercel CLI (fastest first deploy)

1. Install and sign in:

   ```bash
   npm i -g vercel
   vercel login
   ```

2. From the repo root, create a preview deployment:

   ```bash
   vercel
   ```

   Accept defaults (or set Framework Preset to **Other** / FastAPI if prompted). Root directory = `.` (project root). No custom build/output directory.

3. Set env vars (CLI or dashboard), then promote to production:

   ```bash
   vercel env add LLM_API_KEY
   vercel --prod
   ```

### Option B — Git integration (ongoing)

1. Push the repo to GitHub/GitLab/Bitbucket.
2. [Vercel Dashboard](https://vercel.com/new) → Import the repository.
3. Settings:
   - **Root Directory:** repository root
   - **Framework Preset:** FastAPI / Other (auto-detect is fine if `fastapi` is in `pyproject.toml`)
   - **Build Command / Output:** leave empty (Python ASGI — no static export)
4. Add environment variables (section 3).
5. Deploy. Every push to the production branch redeploys; PRs get Preview URLs.

---

## 6. Post-deploy verification

Replace `$HOST` with the deployment URL (e.g. `https://your-project.vercel.app`).

| Check | Command / action | Expect |
| --- | --- | --- |
| UI | Open `$HOST/` | PlateMind form loads |
| Health | `curl -s $HOST/api/health` | `status` ok, `store_loaded` true, non-zero `restaurant_count` |
| Meta | `curl -s $HOST/api/meta/cities` | Non-empty city list |
| Recommend | `POST $HOST/api/recommend` with location/budget/cuisine/min_rating | Top-N items with explanations; or empty/fallback banners when appropriate |
| Docs | Open `$HOST/docs` | OpenAPI UI (optional; disable later if you want to hide it) |

Example recommend call:

```bash
curl -s -X POST "$HOST/api/recommend" \
  -H 'Content-Type: application/json' \
  -d '{"location":"Bangalore","budget":"medium","cuisine":"Italian","min_rating":4.0}'
```

If health fails with a missing-store error, the JSON file was not included in the function bundle — confirm it is committed and listed in `includeFiles`.

---

## 7. Operational constraints

| Topic | Implication |
| --- | --- |
| Serverless | One request-scoped/cold-start function; restaurant data loads from JSON into memory on startup |
| Bundle size | Keep runtime deps lean; ship JSON not Parquet; avoid packaging `data/raw` |
| Cold start | First request after idle may be slower while JSON + pandas load |
| Timeouts | Align `LLM_TIMEOUT_SECONDS` (+ retries) with `maxDuration` and plan limits |
| LLM outages | Engine falls back to heuristic ranking (`source=fallback`); UI already surfaces this |
| CORS | App allows `*`; same-origin UI does not need a separate API host |
| Streamlit | `ui/app.py` is legacy and not part of the Vercel surface |

---

## 8. Updating production data

When the restaurant dataset changes:

1. Run `python -m restaurant_rec.data.ingest` locally (writes Parquet + JSON).
2. Commit the updated `data/processed/restaurants.json`.
3. Redeploy (push or `vercel --prod`).

There is no live ingest on Vercel — Hugging Face download and Parquet tooling stay offline/local.

---

## 9. Rollback

- **Dashboard:** Deployments → previous Production deployment → Promote to Production.
- **CLI:** `vercel rollback` (or redeploy a known-good git SHA).

Keep the last known-good `restaurants.json` in git history so data and code roll back together.

---

## 10. Done when

- [ ] Preview deploy serves `/` and `/api/health` with a loaded store  
- [ ] `LLM_API_KEY` set for Production; live recommend returns LLM-backed explanations when Groq is up  
- [ ] Fallback path verified (temporary bad key or forced failure still returns useful rankings)  
- [ ] Production URL shared; README or team notes updated with the public host if desired
