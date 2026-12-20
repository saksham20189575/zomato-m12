# Implementation Plan: AI-Powered Restaurant Recommendation System

Phase-wise build plan for the Zomato-inspired recommendation service.  
Sources of truth: [problemStatement.md](./problemStatement.md), [architecture.md](./architecture.md).

---

## Overview

| Phase | Focus | Outcome |
| --- | --- | --- |
| **0** | Project scaffolding | Runnable Python package, config, empty modules |
| **1** | Data foundation | Clean restaurant store + hard filters |
| **2** | Recommendation core | LLM rank/explain + deterministic fallback |
| **3** | API | FastAPI endpoints for recommend/meta/health |
| **4** | UI | Preference form + results display |
| **5** | Hardening | Tests, docs, tuning, MVP acceptance |

**Default stack (from architecture):** Python 3.11+, FastAPI, Hugging Face `datasets` + pandas, Groq LLM (OpenAI-compatible API), Streamlit UI.

**MVP success criteria (must pass at end of Phase 5):**

1. User submits location, budget, cuisine, min rating, optional notes  
2. System returns top recommendations with name, cuisine, rating, cost, AI explanation  
3. Recommendations come only from filtered real dataset rows  
4. LLM failures still yield useful heuristic rankings  
5. Data, filter, LLM, API, and UI remain independently changeable  

---

## Phase dependency graph

```mermaid
flowchart LR
  P0[Phase 0 Scaffold] --> P1[Phase 1 Data]
  P1 --> P2[Phase 2 Engine]
  P2 --> P3[Phase 3 API]
  P3 --> P4[Phase 4 UI]
  P4 --> P5[Phase 5 Harden]
  P1 -.->|tests early| P5
  P2 -.->|tests early| P5
```

Phases 0→4 are sequential. Unit tests for filters/parsers can start as soon as those modules exist; Phase 5 consolidates coverage and polish.

---

## Phase 0 — Project scaffolding

**Goal:** Establish the repository layout and installable package so later phases land in a consistent place.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 0.1 | Init project metadata | Create `pyproject.toml` with Python ≥3.11, package name `restaurant_rec` |
| 0.2 | Create package tree | Match [architecture §6](./architecture.md): `src/restaurant_rec/{config,models,data,integration,engine,api}` and `ui/`, `tests/`, `data/{raw,processed}` |
| 0.3 | Config skeleton | `config.py` with pydantic-settings; `.env.example` for `LLM_*`, `CANDIDATE_LIMIT`, `TOP_N`, `DATA_PATH`, budget thresholds |
| 0.4 | Shared schemas stub | Pydantic models: `UserPreferences`, `Restaurant`, `Recommendation`, `RecommendationResponse` (fields can be refined in later phases) |
| 0.5 | Tooling baseline | `.gitignore` (`.env`, caches, `data/raw`), minimal `README.md` with install placeholder |
| 0.6 | Verify install | `pip install -e .` (or `uv sync`) succeeds in a clean venv |

### Deliverables

- Installable package layout  
- `.env.example` and config loader  
- Empty module placeholders with clear ownership  

### Exit criteria

- [ ] Project installs without errors  
- [ ] Directory structure matches architecture  
- [ ] Settings load from env with documented defaults  

### Suggested effort

~0.5 day

---

## Phase 1 — Data foundation

**Goal:** Load the Hugging Face Zomato dataset, normalize it into the canonical restaurant schema, persist a processed store, and implement deterministic hard filters + candidate capping.

Maps to problem statement: **Data Ingestion** + start of **Integration Layer**.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 1.1 | Profile the dataset | Inspect columns/types/null rates for `ManikaSaini/zomato-restaurant-recommendation`; document column → schema mapping |
| 1.2 | Implement `ingest.py` | Download/load via `datasets`; extract name, location/city, cuisine, cost, rating, votes, address; assign stable `id` |
| 1.3 | Normalize fields | Split multi-cuisine strings; coerce numeric cost/rating; lowercase/trim location keys |
| 1.4 | Budget banding | Derive `budget_band` (`low` / `medium` / `high`) from cost percentiles or configurable `BUDGET_LOW_MAX` / `BUDGET_MED_MAX` |
| 1.5 | Persist processed store | Write Parquet (or SQLite) under `data/processed/`; support reload without re-downloading when cache exists |
| 1.6 | Implement `store.py` | Load processed data into memory; query helpers by city (and optional cuisine index) |
| 1.7 | Implement `filter.py` | Hard filters: location, budget band, cuisine contains, `rating >= min_rating`; sort by rating/votes; cap at `CANDIDATE_LIMIT` |
| 1.8 | Empty-candidate path | Return empty candidate list cleanly when filters match nothing (no LLM call later) |
| 1.9 | Manual verification | CLI or short script: run sample prefs (e.g. Bangalore + Italian + medium) and print candidate counts/samples |
| 1.10 | Unit tests | Filter edge cases: case-insensitive location, missing cuisine, null ratings, cap behavior |

### Deliverables

- `data/processed/` artifact  
- `ingest.py`, `store.py`, `filter.py`  
- Sample filter verification output  
- Initial `tests/test_filter.py`  

### Exit criteria

- [ ] Dataset loads and maps to canonical `Restaurant` fields  
- [ ] Budget bands assigned for rows with cost  
- [ ] Hard filters + top-K capping work for representative queries  
- [ ] Zero-match queries return empty candidates without crashing  

### Suggested effort

~1–2 days

---

## Phase 2 — Recommendation core

**Goal:** Build the Groq-backed ranking/explanation path and a deterministic fallback when the LLM fails.

Maps to problem statement: **Integration Layer** (prompt prep) + **Recommendation Engine**.

**LLM provider (MVP):** [Groq](https://console.groq.com/) via its OpenAI-compatible Chat Completions API (`https://api.groq.com/openai/v1`). Use the official `openai` Python SDK (or equivalent) pointed at Groq — do not hardcode a different provider in the client.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 2.1 | Prompt templates | `prompts.py`: system role (rank only from candidates); user payload with preferences + numbered candidate JSON; require strict JSON output |
| 2.2 | Groq LLM client | `llm_client.py`: OpenAI-compatible chat completion against Groq. Defaults: `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-120b`, `LLM_API_KEY` = Groq API key from env. Document `.env` keys (`GROQ_API_KEY` alias optional if settings map it to `LLM_API_KEY`) |
| 2.3 | Response schema | Define expected LLM JSON: `summary`, `recommendations[{restaurant_id, rank, explanation}]`; top N ≤ `TOP_N` |
| 2.4 | Parser + join | Parse JSON (strip fences if needed); drop hallucinated IDs; join to full restaurant records; fill display fields |
| 2.5 | Orchestrator | `recommend.py`: preferences → filter → (if K=0: empty response) → prompt → Groq → parse → `RecommendationResponse` with `source="llm"` |
| 2.6 | Fallback ranking | On timeout, 5xx, rate limit, or invalid JSON: rank candidates by rating/votes; generic explanations; `source="fallback"`; optional single retry before fallback |
| 2.7 | Soft prefs | Pass `additional` free-text into the prompt only (not hard filters); truncate to a safe max length |
| 2.8 | Smoke test | Script or notebook: one live Groq call (real `LLM_API_KEY`) with a small candidate set; one forced-fallback path without calling Groq |
| 2.9 | Unit tests | Prompt contains required fields; parser rejects bad IDs; fallback preserves order rules; mock the Groq client in unit tests (no live key in CI) |

### Deliverables

- `engine/prompts.py`, `llm_client.py` (Groq-configured), `recommend.py`  
- Working end-to-end recommend function (callable without HTTP)  
- `.env.example` entries for Groq (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` / `GROQ_API_KEY`)  
- `tests/test_prompts.py` (and parser/fallback coverage)  

### Exit criteria

- [ ] Groq returns ranked restaurants with explanations for a valid candidate set  
- [ ] Client defaults target Groq’s OpenAI-compatible endpoint and a documented Groq model  
- [ ] Output includes optional summary  
- [ ] Hallucinated restaurant IDs never appear in final results  
- [ ] Fallback path returns usable recommendations with `source="fallback"`  
- [ ] Empty candidates skip the LLM entirely  
- [ ] Missing/invalid Groq API key fails into fallback (or a clear config error), not a hang  

### Suggested effort

~1–2 days

---

## Phase 3 — API layer

**Goal:** Expose the recommendation flow over HTTP with validated request/response schemas.

Maps to problem statement: **User Input** (validation) + wiring to the engine.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 3.1 | FastAPI app | `api/app.py` + router; CORS if UI will call from another origin |
| 3.2 | `GET /api/health` | Simple liveness payload |
| 3.3 | `POST /api/recommend` | Accept `UserPreferences`; return `RecommendationResponse` (summary, filters_applied, candidate_count, recommendations, source) |
| 3.4 | Input validation | Enforce budget enum, `min_rating` in `[0, 5]`, required location; 422 on invalid body |
| 3.5 | Meta endpoints (optional but useful for UI) | `GET /api/meta/cities`, `GET /api/meta/cuisines` from store distinct values |
| 3.6 | Startup data load | Load processed store once on app startup (or lazy singleton); fail fast with clear error if missing |
| 3.7 | Error mapping | Empty results → 200 with empty list + message; unexpected errors → 500 with safe message |
| 3.8 | OpenAPI check | Verify schemas appear correctly in `/docs` |
| 3.9 | API tests | `TestClient` coverage for happy path (mocked LLM), validation errors, empty candidates |

### Deliverables

- Runnable API (`uvicorn restaurant_rec.api.app:app`)  
- Documented OpenAPI for `/recommend`  
- `tests/test_api.py`  

### Exit criteria

- [ ] Valid POST returns recommendations matching architecture response shape  
- [ ] Invalid prefs return 422  
- [ ] Health endpoint works  
- [ ] LLM is mocked in CI tests (no live key required)  

### Suggested effort

~1 day

---

## Phase 4 — Presentation layer (UI)

**Goal:** Let a user enter preferences and see clear, useful recommendation results.

Maps to problem statement: **User Input** + **Output Display**.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 4.1 | Streamlit shell | `ui/app.py` (MVP default); configure API base URL via env |
| 4.2 | Preference form | Location, budget (`low`/`medium`/`high`), cuisine, min rating slider, additional preferences text |
| 4.3 | Optional meta wiring | Populate location/cuisine dropdowns from `/api/meta/*` when available; otherwise free-text inputs |
| 4.4 | Results view | For each recommendation show: name, cuisine, rating, estimated cost, AI explanation; show overall summary |
| 4.5 | UX states | Loading spinner while waiting; empty-state message; error toast/banner; badge or note when `source="fallback"` |
| 4.6 | End-to-end demo | Run API + UI locally; walk through a full successful query and an empty-result query |
| 4.7 | (Optional) React SPA | Only if Streamlit is insufficient; same API contract — do not block MVP |

### Deliverables

- Working Streamlit UI against the live API  
- Demo-ready happy path and empty/fallback paths  

### Exit criteria

- [ ] All required preference fields can be submitted  
- [ ] Results show name, cuisine, rating, cost, explanation  
- [ ] Empty and error states are understandable to a non-technical user  
- [ ] Fallback recommendations are visually distinguishable if `source="fallback"`  

### Suggested effort

~1 day (Streamlit); +1–2 days if choosing React instead

---

## Phase 5 — Hardening and MVP acceptance

**Goal:** Make the project reproducible, observable, and aligned with architecture non-functionals; formally pass MVP success criteria.

### Tasks

| ID | Task | Details |
| --- | --- | --- |
| 5.1 | Test suite pass | Ensure filter, prompt/parser, and API tests are green; add any gaps found during UI demo |
| 5.2 | Logging | Request-scoped logs: filter counts, latency, `source`, candidate_count; avoid logging API keys or oversized prompts |
| 5.3 | Security hygiene | Confirm secrets only via env; truncate `additional` text; `.env` gitignored |
| 5.4 | Tuning pass | Adjust budget thresholds, `CANDIDATE_LIMIT`, `TOP_N` using a small set of real preference queries |
| 5.5 | README quickstart | Install, ingest/process data, set `.env`, run API, run UI, example curl for `/recommend` |
| 5.6 | Docs sync | Confirm `problemStatement.md`, `architecture.md`, and this plan still match what was built; note any intentional deviations |
| 5.7 | MVP checklist | Run the acceptance checklist below and record results |

### Deliverables

- Green test suite  
- Complete README quickstart  
- Tuned defaults for K / top-N / budget bands  
- MVP acceptance record (even if informal in README or PR description)  

### Exit criteria

- [ ] All five MVP success criteria satisfied  
- [ ] New contributor can run the demo from README alone  
- [ ] LLM outage still yields ranked results via fallback  
- [ ] No secrets committed  

### Suggested effort

~1 day

---

## MVP acceptance checklist

Use at the end of Phase 5:

| # | Check | Pass? |
| --- | --- | --- |
| 1 | Submit location, budget, cuisine, min rating, optional notes via UI | |
| 2 | Response includes restaurant name, cuisine, rating, estimated cost, AI explanation | |
| 3 | Every recommended restaurant exists in the filtered candidate set / dataset | |
| 4 | With LLM disabled or forced to fail, UI still shows heuristic recommendations | |
| 5 | Changing prompt templates does not require UI changes; changing UI does not require filter changes | |
| 6 | Empty filter match shows a clear empty state (no crash, no LLM call) | |
| 7 | README steps reproduce the demo on a clean machine | |

---

## Suggested timeline (solo MVP)

| Phase | Duration | Cumulative |
| --- | --- | --- |
| 0 Scaffold | 0.5 day | 0.5 |
| 1 Data | 1–2 days | 2.5 |
| 2 Engine | 1–2 days | 4.5 |
| 3 API | 1 day | 5.5 |
| 4 UI | 1 day | 6.5 |
| 5 Harden | 1 day | **~7–8 days** |

Compress by overlapping 1.10 / 2.9 tests with feature work, or expand if choosing React UI or a local-only LLM setup that needs extra ops time.

---

## Work sequence cheat sheet

Practical order of first commits / PRs:

1. Scaffold + config + schemas  
2. Ingest + processed store  
3. Filters + CLI verification  
4. Prompts + LLM client + orchestrator + fallback  
5. FastAPI routes  
6. Streamlit UI  
7. Tests polish + README + tuning  

---

## Explicitly deferred (post-MVP)

Do **not** schedule these inside Phases 0–5 (see architecture §11–12):

- User accounts, history, collaborative filtering  
- Live Zomato booking/payments APIs  
- True geospatial / distance search  
- Multi-turn conversational agent  
- Vector embeddings for soft preference retrieval  
- Postgres, auth, rate limiting, prompt A/B platform  

Revisit after MVP acceptance if product needs grow.

---

## Risk register (build-time)

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Dataset column names differ from assumptions | Blocks Phase 1 | Profile first (task 1.1); keep mapping in one place |
| LLM returns non-JSON / invents IDs | Bad UX | Strict parse + ID allowlist + fallback (Phase 2) |
| Too many candidates → cost/latency | Slow/expensive demos | Enforce `CANDIDATE_LIMIT`; pre-sort before prompt |
| HF download flaky offline | Blocks ingest | Cache under `data/raw`; commit instructions for processed artifact |
| Groq API key missing in demo | Engine fails | Clear startup error + documented fallback demo mode without live Groq |

---

## How to use this plan

1. Complete phases in order; do not start UI before a callable `recommend()` exists.  
2. Treat each phase’s **exit criteria** as the merge bar for that slice of work.  
3. Prefer vertical slices inside a phase (e.g. filter + test) over large untested batches.  
4. When implementation diverges from [architecture.md](./architecture.md), update architecture and this plan in the same change.  
