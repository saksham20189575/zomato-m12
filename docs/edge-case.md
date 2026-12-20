# Edge Cases & Corner Scenarios

Catalog of edge cases and corner scenarios for every phase in [implementation-plan.md](./implementation-plan.md).  
Use during implementation, unit/API tests, and MVP acceptance.

**Severity legend**

| Level | Meaning |
| --- | --- |
| **P0** | Crash, wrong restaurants, data loss, or secret leak — must handle |
| **P1** | Incorrect/empty UX or degraded path without clear signal — should handle for MVP |
| **P2** | Polish / rare; nice to handle before demo hardening |

**Status columns** are left blank for tracking (`Open` / `Handled` / `Deferred`).

---

## Phase 0 — Project scaffolding

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E0.1 | Python version &lt; 3.11 | Install fails with a clear version requirement, not a cryptic import error | P1 | |
| E0.2 | Missing `.env` file | App uses documented defaults; LLM calls fail later with a clear “key missing” message, not a stack trace at import | P1 | |
| E0.3 | `.env` committed accidentally | `.gitignore` blocks `.env`; document check in Phase 5 | P0 | |
| E0.4 | Invalid env types (e.g. `CANDIDATE_LIMIT=abc`) | Config load fails fast with validation error naming the variable | P1 | |
| E0.5 | `CANDIDATE_LIMIT=0` or negative | Reject at config/schema validation; never silently treat as “all rows” | P0 | |
| E0.6 | `TOP_N` &gt; `CANDIDATE_LIMIT` | Clamp or validate (`TOP_N <= CANDIDATE_LIMIT`); document chosen rule | P1 | |
| E0.7 | Editable install from wrong cwd | README specifies install from repo root; package imports resolve | P2 | |
| E0.8 | Empty stub modules imported | Placeholder modules import without side effects (no network, no dataset load) | P1 | |
| E0.9 | Budget threshold env inverted (`LOW_MAX` ≥ `MED_MAX`) | Config validation rejects inconsistent banding thresholds | P1 | |
| E0.10 | Extra unknown env vars | Ignored safely; do not crash settings load | P2 | |

---

## Phase 1 — Data foundation

### 1.A Ingestion & normalization

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E1.1 | Hugging Face download fails / offline | Clear error; retry or use cached `data/raw` if present; do not write partial corrupt processed file | P0 | |
| E1.2 | Dataset schema differs from assumed column names | Mapping layer fails with explicit “missing column X” rather than silent empty fields | P0 | |
| E1.3 | Duplicate restaurant rows | Stable `id` strategy (hash of key fields or source id); duplicates don’t explode candidate lists unchecked | P1 | |
| E1.4 | Missing restaurant name | Drop row or mark unusable; never recommend a blank-named venue | P0 | |
| E1.5 | Null / missing location | Exclude from location-filtered queries; don’t match every city | P0 | |
| E1.6 | Null cost / price | `budget_band` = null; when user filters by budget, exclude these rows (or document alternate rule) | P1 | |
| E1.7 | Null rating | Exclude when `min_rating` filter applied; don’t treat null as 0 or 5 | P0 | |
| E1.8 | Rating outside 0–5 (e.g. 10-point scale or garbage) | Coerce/normalize or drop; document scale assumption after profiling | P1 | |
| E1.9 | Cost as string (`"1,200"`, `"₹500"`, `"NA"`) | Parse currency/commas; unparseable → null cost | P1 | |
| E1.10 | Multi-cuisine string formats (`"Italian, Chinese"`, `"Italian/Chinese"`, `"North Indian"`) | Split on consistent delimiters; preserve multi-word cuisine names | P1 | |
| E1.11 | Empty cuisine string | Treat as no cuisine match for cuisine filters | P1 | |
| E1.12 | Extreme outliers (cost_for_two = 0 or 1e9) | Banding still runs; outliers land in low/high without crashing percentile math | P1 | |
| E1.13 | All costs identical | Percentile banding degenerates; fall back to fixed thresholds or single-band warning | P1 | |
| E1.14 | Non-UTF8 / special characters in names | Preserve Unicode; no encoding crash on read/write Parquet | P1 | |
| E1.15 | Very large dataset (memory pressure) | Ingest streams or chunk if needed; processed load documents memory expectation | P2 | |
| E1.16 | Re-ingest overwrites processed store mid-read | Atomic write (temp file + replace) so readers never see half-written Parquet | P1 | |
| E1.17 | Processed file missing on store load | Fail with actionable message (“run ingest first”) | P0 | |
| E1.18 | Processed file corrupt / wrong schema version | Detect and fail clearly; avoid cryptic pandas errors only | P1 | |
| E1.19 | Location aliases (`"Bengaluru"` vs `"Bangalore"`, `"New Delhi"` vs `"Delhi"`) | Document MVP = substring/normalized match only; optional alias map is enhancement | P2 | |
| E1.20 | Leading/trailing whitespace & mixed case in city/cuisine | Normalize (trim + casefold) on ingest and on query | P0 | |

### 1.B Filtering & candidate capping

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E1.21 | Zero matches after filters | Return empty candidate list; no exception | P0 | |
| E1.22 | Exactly 1 match | Return single candidate; capping still works | P1 | |
| E1.23 | Matches ≫ `CANDIDATE_LIMIT` | Sort by rating/votes then cap at K; deterministic order for ties | P0 | |
| E1.24 | Ties on rating (many 4.5s) | Stable secondary key (votes, then name/id) so caps are reproducible | P1 | |
| E1.25 | Cuisine filter with substring hazards (`"Indian"` vs `"North Indian"`, `"Thai"` vs `"Thailand"` if present) | Prefer token/list membership over naive raw substring where possible; document behavior | P1 | |
| E1.26 | Cuisine omitted / null in preferences | Do not filter on cuisine; all cuisines eligible | P0 | |
| E1.27 | `min_rating = 0` | Includes all rated restaurants (nulls still excluded per E1.7) | P1 | |
| E1.28 | `min_rating = 5` | Only perfect scores; often empty — valid empty path | P1 | |
| E1.29 | Location that exists but wrong budget | Empty or sparse results; not an error | P1 | |
| E1.30 | Location typo (`"Bangalor"`) | Empty candidates (MVP); no fuzzy match required | P2 | |
| E1.31 | Filter with only whitespace location | Treat as invalid preference (caught in API/schema); filters should not run on blank | P0 | |
| E1.32 | Additional prefs present at filter stage | Ignored by hard filters (soft only later) | P0 | |
| E1.33 | City appears in address but not city field | MVP uses canonical location/city field only; document limitation | P2 | |
| E1.34 | Budget band filter when band is null on row | Row excluded from budget-scoped queries | P1 | |

---

## Phase 2 — Recommendation core

### 2.A Prompting & LLM I/O

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E2.1 | Empty candidate set | Skip LLM entirely; empty `RecommendationResponse` | P0 | |
| E2.2 | Missing `LLM_API_KEY` | Fail into fallback (or explicit config error before call); never hang | P0 | |
| E2.3 | Wrong model name / 404 from provider | Retry once optional → fallback with `source="fallback"` | P0 | |
| E2.4 | Provider timeout | Retry once → fallback | P0 | |
| E2.5 | Provider 429 / rate limit | Backoff or immediate fallback; don’t tight-loop | P1 | |
| E2.6 | Provider 5xx | Retry once → fallback | P0 | |
| E2.7 | Network DNS / connection error | Fallback; log error class without leaking key | P0 | |
| E2.8 | LLM returns markdown fences around JSON | Strip fences and parse | P0 | |
| E2.9 | LLM returns prose + JSON | Extract JSON object if possible; else fallback | P1 | |
| E2.10 | LLM returns invalid JSON | Retry optional → fallback | P0 | |
| E2.11 | LLM returns valid JSON but wrong shape (missing fields) | Validate; partial repair if safe; else fallback | P0 | |
| E2.12 | Hallucinated `restaurant_id` not in candidates | Drop those items; continue with valid ones; if none valid → fallback | P0 | |
| E2.13 | Duplicate IDs in LLM output | Keep best rank / first occurrence; no duplicate rows in response | P1 | |
| E2.14 | LLM returns more than `TOP_N` | Truncate to `TOP_N` after validation | P1 | |
| E2.15 | LLM returns empty `recommendations` array | Fallback ranking | P1 | |
| E2.16 | LLM ranks fewer than available candidates | Accept; return what was valid (≤ TOP_N) | P1 | |
| E2.17 | Rank numbers missing / non-contiguous / ties | Re-assign ranks 1..n by response order after filtering | P1 | |
| E2.18 | Explanation empty or whitespace | Substitute short default explanation or fallback that item | P1 | |
| E2.19 | Explanation extremely long | Truncate for API/UI; don’t break payload size | P2 | |
| E2.20 | Summary missing | Allow null/omit; UI still shows item explanations | P1 | |
| E2.21 | LLM invents restaurants not in prompt | Blocked by ID allowlist (same as E2.12) | P0 | |
| E2.22 | Prompt token overflow (K too large / fat fields) | Cap fields sent (id, name, cuisine, rating, cost); enforce K | P0 | |
| E2.23 | `additional` preferences empty | Prompt still valid without soft-pref section | P1 | |
| E2.24 | `additional` very long / injection-like text | Truncate to max length; instruct model to treat as user preference text only | P0 | |
| E2.25 | Soft prefs contradict hard filters (e.g. “cheap” but budget=high) | LLM may comment; hard filters remain authoritative for candidate set | P1 | |
| E2.26 | Non-English `additional` text | Pass through; model handles best-effort | P2 | |
| E2.27 | Concurrent recommend calls | Client/orchestrator safe; no shared mutable prompt corruption | P1 | |

### 2.B Fallback & join

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E2.28 | Fallback with K candidates | Sort by rating/votes; take top `TOP_N`; `source="fallback"`; generic explanations | P0 | |
| E2.29 | Fallback with K &lt; `TOP_N` | Return all K | P1 | |
| E2.30 | Join after LLM: candidate removed between filter and join (shouldn’t happen in MVP) | Drop missing IDs safely | P2 | |
| E2.31 | Mixed valid + invalid LLM rows | Return only valid joined rows; if zero valid → fallback | P0 | |
| E2.32 | Retry succeeds after first failure | `source="llm"`; do not mark fallback | P1 | |
| E2.33 | Retry also fails | Single fallback path; no infinite retries | P0 | |

---

## Phase 3 — API layer

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E3.1 | Missing required `location` | `422` with field error | P0 | |
| E3.2 | Empty string / whitespace `location` | `422` | P0 | |
| E3.3 | Invalid `budget` (e.g. `"expensive"`) | `422` | P0 | |
| E3.4 | `min_rating` &lt; 0 or &gt; 5 | `422` | P0 | |
| E3.5 | `min_rating` as string `"4.0"` | Coerce if JSON number-like allowed by parser; else `422` — be consistent | P1 | |
| E3.6 | Extra unknown JSON fields | Ignore (Pydantic default) or reject — pick one and document | P2 | |
| E3.7 | Wrong content type / malformed JSON body | `422` | P1 | |
| E3.8 | `GET` instead of `POST` on `/recommend` | `405` | P2 | |
| E3.9 | Empty candidates from engine | `200` with empty `recommendations` and clear message/meta | P0 | |
| E3.10 | Engine unexpected exception | `500` with safe generic message; details in logs only | P0 | |
| E3.11 | Processed store missing at startup | App fails fast on startup **or** `/health`/`/recommend` returns clear 503 — choose one | P0 | |
| E3.12 | `/health` while store unloaded | Reflect degraded status if using lazy load; don’t lie “ok” if recommend can’t run | P1 | |
| E3.13 | Meta cities/cuisines on empty store | `200` with empty lists | P1 | |
| E3.14 | Very large `additional` in body | Enforce max length at schema (e.g. 500–1000 chars) → `422` | P0 | |
| E3.15 | Unicode in location/cuisine | Accepted and passed through | P1 | |
| E3.16 | CORS preflight from Streamlit/browser | Configured origins succeed; others fail cleanly | P1 | |
| E3.17 | Concurrent requests | Thread/async safety for in-memory store reads | P1 | |
| E3.18 | Response always includes display fields | Even on fallback: name, cuisine, rating, cost, explanation present (nulls only where data missing) | P0 | |
| E3.19 | `source` field omitted | Never; always `"llm"` or `"fallback"` (or equivalent empty-source policy for zero results) | P0 | |
| E3.20 | OpenAPI / docs generation with recursive models | `/docs` loads without error | P2 | |
| E3.21 | Trailing slash route mismatch | Consistent redirects or dual routes; UI won’t 404 | P2 | |

---

## Phase 4 — Presentation layer (UI)

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E4.1 | API unreachable / wrong base URL | User-visible connection error; no blank screen | P0 | |
| E4.2 | API slow (LLM latency) | Loading indicator until response or timeout message | P0 | |
| E4.3 | Submit with empty required fields | Client-side validation before call | P0 | |
| E4.4 | Double-click submit | Disable button / ignore in-flight duplicate submits | P1 | |
| E4.5 | Empty recommendations (`200`) | Friendly empty state (“No restaurants matched…”) with filter hints | P0 | |
| E4.6 | `source="fallback"` | Visible note that ranking is heuristic / AI unavailable | P0 | |
| E4.7 | Partial nulls (missing cost or rating on a row) | Show “N/A” / em dash; don’t crash render | P0 | |
| E4.8 | Cuisine as list vs string | Render join (e.g. comma-separated) safely | P1 | |
| E4.9 | Long explanation text | Wrap / clamp with expand; layout doesn’t overflow | P2 | |
| E4.10 | Meta dropdowns fail but recommend works | Fall back to free-text inputs | P1 | |
| E4.11 | Meta returns huge city list | Searchable select or free-text; UI remains usable | P2 | |
| E4.12 | `min_rating` slider at extremes (0 and 5) | Allowed; results may be empty at 5 | P1 | |
| E4.13 | Special characters in additional prefs | Sent as-is (within max length); no XSS if moving to web SPA later | P1 | |
| E4.14 | Session rerun (Streamlit) clears results unexpectedly | Document behavior or persist last result in session state intentionally | P2 | |
| E4.15 | API `422` validation errors | Show field-level messages, not raw JSON dump only | P1 | |
| E4.16 | API `500` | Friendly error + “try again”; no stack trace in UI | P0 | |
| E4.17 | Zero-result then successful second search | Previous empty state clears; new results show | P1 | |
| E4.18 | Missing summary in response | Hide summary section; still show cards | P1 | |
| E4.19 | Rank display out of order in JSON | Sort by `rank` before render | P1 | |
| E4.20 | Accessibility: keyboard-only form submit | Form operable without mouse (Streamlit limits noted) | P2 | |

---

## Phase 5 — Hardening & MVP acceptance

| ID | Scenario | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- |
| E5.1 | Tests without real LLM key | Suite passes with mocks; CI green | P0 | |
| E5.2 | Tests accidentally call live LLM | Guard with mocks/fixtures; fail CI if network LLM used | P1 | |
| E5.3 | Logs include API key or full secrets | Must not; redact env secrets | P0 | |
| E5.4 | Logs include enormous prompts every request | Truncate / sample; keep filter counts + latency | P1 | |
| E5.5 | README steps on clean machine fail | Fix docs until reproducible | P0 | |
| E5.6 | Tuned thresholds make common cities empty | Re-balance bands/`min_rating` defaults using sample queries | P1 | |
| E5.7 | `CANDIDATE_LIMIT` too high after tuning | Latency/cost spike; enforce upper bound in config validation | P1 | |
| E5.8 | Docs drift from code (architecture vs impl) | Sync docs or record intentional deviations | P1 | |
| E5.9 | Fallback demo mode undocumented | README explains how to demo without LLM key | P1 | |
| E5.10 | `.env.example` has fake key that looks real | Use obvious placeholders only | P1 | |
| E5.11 | Windows vs macOS path separators in `DATA_PATH` | Pathlib-based paths work cross-platform | P2 | |
| E5.12 | Parallel test runs mutate shared processed file | Tests use fixtures/temp data; no cross-talk | P1 | |
| E5.13 | MVP checklist item fails late | Treat as release blocker; fix or explicitly defer with doc note | P0 | |

---

## Cross-phase scenarios

These span multiple phases; verify at integration time.

| ID | Scenario | Phases | Expected behavior | Sev | Status |
| --- | --- | --- | --- | --- | --- |
| EX.1 | End-to-end: valid prefs → LLM success | 1–4 | UI shows ranked rows with explanations; `source=llm` | P0 | |
| EX.2 | End-to-end: valid prefs → LLM down | 2–4 | UI shows fallback rankings + fallback notice | P0 | |
| EX.3 | End-to-end: filters match nothing | 1–4 | No LLM call; empty UI state; `200` | P0 | |
| EX.4 | Preference with cuisine + additional vibe | 1–2 | Hard filter by cuisine; vibe only in prompt | P0 | |
| EX.5 | Store reload after re-ingest while API running | 1,3 | Document restart requirement **or** support safe reload | P2 | |
| EX.6 | Change prompt template without UI change | 2,4 | UI still works (MVP criterion 5) | P1 | |
| EX.7 | Change UI labels without filter change | 1,4 | Same API contract; filters unchanged | P1 | |
| EX.8 | Budget filter + null-cost restaurants dominate city | 1–2 | Null-cost excluded; may yield empty — empty path OK | P1 | |
| EX.9 | TOP_N=5 but only 2 candidates | 2–4 | Return 2; UI doesn’t show placeholders for 3–5 | P1 | |
| EX.10 | User enters city not in dataset | 1–4 | Empty results, not 500 | P0 | |

---

## Suggested test mapping

Minimum automated coverage targets (expand in Phase 5):

| Area | Edge IDs to cover first |
| --- | --- |
| Config | E0.4, E0.5, E0.6, E0.9 |
| Ingest/normalize | E1.4–E1.11, E1.20 |
| Filters | E1.21–E1.28, E1.31–E1.32 |
| Parser/LLM | E2.1, E2.8, E2.10–E2.14, E2.21, E2.24 |
| Fallback | E2.28–E2.29, E2.31, E2.33 |
| API | E3.1–E3.4, E3.9–E3.11, E3.14, E3.18–E3.19 |
| UI (manual OK for MVP) | E4.1–E4.7, E4.15–E4.16 |
| Hardening | E5.1, E5.3, E5.5 |

---

## How to use this document

1. While implementing a phase, skim that phase’s table and handle all **P0** rows before calling the phase done.  
2. Add regression tests for P0/P1 rows as modules land (don’t wait only for Phase 5).  
3. Mark **Status** as you close items; move true out-of-scope items to **Deferred** with a one-line reason.  
4. When a new production bug appears, add a row here and link the fix.  
5. Keep aligned with [architecture.md](./architecture.md) failure modes (LLM timeout, invalid JSON, empty candidates, fallback ranking).  
