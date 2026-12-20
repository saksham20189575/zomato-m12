# Architecture: AI-Powered Restaurant Recommendation System

This document defines the system architecture for the Zomato-inspired restaurant recommendation service described in [problemStatement.md](./problemStatement.md).

---

## 1. Goals and Constraints

| Concern | Decision |
| --- | --- |
| Primary goal | Personalized restaurant recommendations from structured data + LLM reasoning |
| Dataset | Hugging Face `ManikaSaini/zomato-restaurant-recommendation` |
| Latency | Prefer sub-5s responses for typical preference queries |
| Cost | Minimize LLM token usage via pre-filtering before prompt injection |
| Scope (MVP) | Single-user request/response flow; no auth, payments, or real-time booking |
| Extensibility | Clear module boundaries so ranking, prompts, and UI can evolve independently |

---

## 2. High-Level Architecture

The system is a layered request/response pipeline: preferences enter through a UI, pass through a filtering/integration layer, are ranked and explained by an LLM, and return as structured recommendations.

```mermaid
flowchart LR
  U[User] --> UI[Presentation Layer]
  UI --> API[API Layer]
  API --> INT[Integration Layer]
  INT --> DS[(Restaurant Store)]
  INT --> LLM[Recommendation Engine / LLM]
  LLM --> API
  API --> UI
```

### Component responsibilities

| Layer | Responsibility |
| --- | --- |
| **Presentation** | Collect preferences; render ranked recommendations and explanations |
| **API** | Validate input; orchestrate the recommendation flow; return JSON |
| **Integration** | Filter/rank-candidate selection from the dataset; build LLM context |
| **Data** | Load, clean, and serve restaurant records |
| **Recommendation Engine** | Prompt LLM; parse ranked results and explanations |

---

## 3. End-to-End Request Flow

```mermaid
sequenceDiagram
  actor User
  participant UI as Presentation
  participant API as API Layer
  participant Filter as Integration / Filter
  participant Store as Restaurant Store
  participant LLM as LLM Provider

  User->>UI: Submit preferences
  UI->>API: POST /api/recommend
  API->>API: Validate schema
  API->>Filter: Build filter query
  Filter->>Store: Query by location, cuisine, budget, rating
  Store-->>Filter: Candidate restaurants (N)
  Filter->>Filter: Cap / sort candidates (top K)
  Filter->>LLM: Prompt with preferences + candidates
  LLM-->>Filter: Ranked list + explanations
  Filter-->>API: Normalized RecommendationResponse
  API-->>UI: JSON payload
  UI-->>User: Render top recommendations
```

### Flow stages (mapped to problem statement)

1. **Data Ingestion** — one-time (or scheduled) load/preprocess into the restaurant store  
2. **User Input** — preferences collected in the UI and validated by the API  
3. **Integration Layer** — hard filters produce a small candidate set  
4. **Recommendation Engine** — LLM ranks candidates and writes explanations  
5. **Output Display** — UI presents name, cuisine, rating, cost, and AI explanation  

---

## 4. Recommended Tech Stack

Chosen for a learning/MVP build with clear Python data tooling and a simple web surface.

| Area | Choice | Rationale |
| --- | --- | --- |
| Language | Python 3.11+ | Strong HF / data / LLM ecosystem |
| API | FastAPI | Typed schemas, fast iteration, OpenAPI docs |
| Data loading | `datasets` (Hugging Face) + pandas | Native access to the Zomato dataset |
| Persistence (MVP) | In-memory / Parquet / SQLite | Avoid infra overhead; swap later if needed |
| LLM | OpenAI-compatible API (e.g. GPT-4o-mini) or local via Ollama | Easy prompt iteration; env-swappable |
| Frontend (MVP) | Streamlit **or** simple React/Vite form | Streamlit fastest for demo; React if richer UI is required |
| Config / secrets | `.env` + pydantic-settings | Keep API keys out of source |
| Packaging | `uv` or `pip` + `pyproject.toml` | Reproducible installs |

> **Default MVP path:** FastAPI backend + Streamlit UI. Swap Streamlit for a React SPA later without changing the recommendation core.

---

## 5. Logical Components

### 5.1 Data Ingestion Module

**Purpose:** Load the Hugging Face dataset once, normalize fields, and expose a queryable store.

**Pipeline:**

```mermaid
flowchart TD
  HF[Hugging Face Dataset] --> Load[Load split]
  Load --> Clean[Clean / normalize columns]
  Clean --> Map[Map to Restaurant schema]
  Map --> Store[(Restaurant Store)]
```

**Canonical restaurant fields**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string | Stable unique key |
| `name` | string | Restaurant name |
| `location` / `city` | string | Normalized city/area |
| `cuisine` | list[string] | Split multi-cuisine strings |
| `cost_for_two` | number \| null | Used for budget banding |
| `budget_band` | `low` \| `medium` \| `high` | Derived from cost thresholds |
| `rating` | float \| null | Minimum-rating filter |
| `votes` | int \| null | Optional confidence signal |
| `address` | string \| null | Display only |
| `extra` | object | Catch-all for dataset-specific columns |

**Budget banding (example thresholds — tune after profiling the dataset):**

- `low`: cost_for_two &lt; P33  
- `medium`: P33–P66  
- `high`: &gt; P66  

**Outputs of ingestion:**

- Cleaned table on disk (Parquet/SQLite)  
- In-memory index by city (and optionally cuisine) for fast filtering  

---

### 5.2 User Preference Model

```text
UserPreferences
├── location: string          # e.g. "Bangalore"
├── budget: low|medium|high
├── cuisine: string | null    # e.g. "Italian"
├── min_rating: float         # e.g. 4.0
└── additional: string | null # free-text soft preferences
```

Validation rules:

- `location` required, non-empty  
- `budget` one of the three bands  
- `min_rating` in `[0, 5]`  
- `additional` optional; passed to the LLM (not used for hard filters)  

---

### 5.3 Integration Layer (Candidate Selection)

**Purpose:** Reduce the full dataset to a small candidate set so the LLM only reasons over relevant rows.

**Hard filters (deterministic):**

1. Match `location` (case-insensitive; city/area contains or equals)  
2. Match `budget_band` if present  
3. Cuisine contains requested cuisine (if provided)  
4. `rating >= min_rating` (treat null rating as exclude or deprioritize)  

**Soft ranking before LLM (optional but recommended):**

- Prefer higher rating / more votes  
- Cap at `K` candidates (e.g. 15–25) to control token cost  

**Outputs:**

- `CandidateRestaurant[]` serialized into the LLM prompt  
- Metadata: total matches before cap, filters applied  

If zero candidates remain, return a structured empty result with a clear message — **do not** call the LLM.

---

### 5.4 Recommendation Engine (LLM)

**Purpose:** Rank candidates and produce human-readable explanations.

```mermaid
flowchart TD
  Prefs[UserPreferences] --> Prompt[Prompt Builder]
  Cands[Candidates K] --> Prompt
  Prompt --> Call[LLM API call]
  Call --> Parse[Parse structured output]
  Parse --> Norm[Normalize RecommendationResponse]
```

**Prompt design principles:**

- System role: restaurant recommendation assistant; rank only from provided candidates  
- User message: preferences + numbered candidate JSON  
- Instruct: return **strict JSON** only (no markdown fences)  
- Require: ranked list (top N ≤ 5), each with `restaurant_id`, `rank`, `explanation`  
- Optionally: one-sentence overall summary  

**Example response schema from LLM:**

```json
{
  "summary": "Best fits for Italian under a medium budget in Bangalore.",
  "recommendations": [
    {
      "restaurant_id": "abc123",
      "rank": 1,
      "explanation": "Strong Italian focus, 4.5 rating, and cost aligns with medium budget."
    }
  ]
}
```

**Post-processing:**

- Join LLM ranks back to full restaurant records by `restaurant_id`  
- Drop hallucinated IDs not in the candidate set  
- Fill display fields: name, cuisine, rating, estimated cost, explanation  

**Failure modes:**

| Failure | Handling |
| --- | --- |
| LLM timeout / 5xx | Retry once; then return candidates sorted by rating with a “fallback ranking” flag |
| Invalid JSON | Repair attempt (strip fences) or fallback ranking |
| Empty recommendations | Fallback to top-rated candidates |

---

### 5.5 API Layer

**Base path:** `/api`

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Liveness |
| `GET` | `/meta/cities` | Distinct locations for UI dropdowns (optional) |
| `GET` | `/meta/cuisines` | Distinct cuisines (optional) |
| `POST` | `/recommend` | Main recommendation endpoint |

**`POST /recommend` request**

```json
{
  "location": "Bangalore",
  "budget": "medium",
  "cuisine": "Italian",
  "min_rating": 4.0,
  "additional": "family-friendly, quiet ambience"
}
```

**`POST /recommend` response**

```json
{
  "summary": "...",
  "filters_applied": {
    "location": "Bangalore",
    "budget": "medium",
    "cuisine": "Italian",
    "min_rating": 4.0
  },
  "candidate_count": 18,
  "recommendations": [
    {
      "rank": 1,
      "name": "Trattoria XYZ",
      "cuisine": ["Italian"],
      "rating": 4.5,
      "estimated_cost": 1200,
      "budget_band": "medium",
      "explanation": "..."
    }
  ],
  "source": "llm"
}
```

`source` is `"llm"` or `"fallback"` so the UI can disclose when ranking was heuristic.

---

### 5.6 Presentation Layer

**MVP (Streamlit):**

- Form: location, budget select, cuisine, min rating slider, additional text  
- Results: cards/rows for each recommendation with required fields  
- Empty / error / fallback states  

**Later (React/Vite):**

- Same contract against FastAPI  
- Prefer accessible form controls and progressive loading while the LLM responds  

**Display fields (required by problem statement):**

- Restaurant name  
- Cuisine  
- Rating  
- Estimated cost  
- AI-generated explanation  

---

## 6. Proposed Repository Layout

```text
m1/
├── docs/
│   ├── problemStatement.md
│   └── architecture.md
├── data/
│   ├── raw/                 # optional cache of HF download
│   └── processed/           # parquet / sqlite
├── src/
│   └── restaurant_rec/
│       ├── __init__.py
│       ├── config.py        # settings from env
│       ├── models.py        # pydantic schemas
│       ├── data/
│       │   ├── ingest.py    # HF load + clean
│       │   └── store.py     # query interface
│       ├── integration/
│       │   └── filter.py    # hard filters + candidate cap
│       ├── engine/
│       │   ├── prompts.py
│       │   ├── llm_client.py
│       │   └── recommend.py # orchestration
│       └── api/
│           ├── app.py       # FastAPI app
│           └── routes.py
├── ui/
│   └── app.py               # Streamlit (MVP)
├── tests/
│   ├── test_filter.py
│   ├── test_prompts.py
│   └── test_api.py
├── .env.example
├── pyproject.toml
└── README.md
```

---

## 7. Configuration

| Variable | Purpose |
| --- | --- |
| `LLM_API_KEY` | Provider API key |
| `LLM_BASE_URL` | Optional; for OpenAI-compatible / local gateways |
| `LLM_MODEL` | Model name |
| `CANDIDATE_LIMIT` | Max restaurants sent to LLM (default 20) |
| `TOP_N` | Recommendations returned (default 5) |
| `DATA_PATH` | Path to processed restaurant store |
| `BUDGET_LOW_MAX` / `BUDGET_MED_MAX` | Optional override for cost banding |

---

## 8. Data & Control Flow Summary

```mermaid
flowchart TB
  subgraph ingest [Offline / Startup]
    HF[HF Dataset] --> Clean[Normalize + band budget]
    Clean --> Store[(Processed Store)]
  end

  subgraph online [Online Request]
    Pref[Preferences] --> Validate[Validate]
    Validate --> HardFilter[Hard filters]
    Store --> HardFilter
    HardFilter --> Cap[Top K candidates]
    Cap -->|K == 0| Empty[Empty response]
    Cap -->|K > 0| Prompt[Build prompt]
    Prompt --> LLM[LLM rank + explain]
    LLM --> Join[Join IDs to records]
    Join --> Resp[RecommendationResponse]
  end
```

---

## 9. Non-Functional Considerations

| Area | Approach |
| --- | --- |
| **Performance** | Pre-filter aggressively; cache processed dataset in memory after first load |
| **Cost** | Cap `K`; use a small/cheap model for ranking; avoid dumping full dataset into prompts |
| **Reliability** | Deterministic fallback ranking when LLM fails |
| **Observability** | Log request id, filter counts, latency, `source` (llm/fallback), token usage if available |
| **Security** | API key only via env; do not log full prompts with secrets; sanitize user free-text length |
| **Testing** | Unit tests for filters and parsers; contract tests for API; mock LLM client in CI |

---

## 10. Implementation Phases

### Phase 1 — Data foundation
- Ingest HF dataset, normalize schema, persist processed store  
- Implement hard filters + candidate capping  
- CLI or notebook to verify filter results  

### Phase 2 — Recommendation core
- Prompt templates + LLM client  
- Orchestrator: filter → prompt → parse → join  
- Fallback ranking path  

### Phase 3 — API
- FastAPI `/recommend` + health/meta endpoints  
- Pydantic request/response models  

### Phase 4 — UI
- Streamlit (or React) preference form and results view  
- Empty, loading, fallback, and error states  

### Phase 5 — Hardening
- Tests, logging, `.env.example`, README quickstart  
- Tune budget thresholds and `K` / `TOP_N` from real queries  

---

## 11. Out of Scope (MVP)

- User accounts, history, and collaborative filtering  
- Live Zomato API / booking / payments  
- Geospatial distance search beyond city/area string match  
- Multi-turn conversational agent  
- Production-scale vector search (can be a later enhancement if semantic cuisine/ambience matching is needed)

---

## 12. Future Extensions

- Embeddings + vector retrieval for soft preference matching (`additional` text)  
- Caching repeated preference signatures  
- A/B testing of prompt variants  
- Replace in-memory store with Postgres  
- Auth and rate limiting for public deployment  

---

## 13. Success Criteria

The architecture is successful for MVP when:

1. A user can submit location, budget, cuisine, min rating, and optional notes  
2. The system returns top recommendations with name, cuisine, rating, cost, and AI explanation  
3. Recommendations are drawn only from filtered real dataset rows (no invented restaurants)  
4. LLM failures still yield useful heuristic rankings  
5. Modules (data, filter, LLM, API, UI) can be changed independently  
