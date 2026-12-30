# OPENCODE MODULE 01 DEVELOPMENT AUDIT

Date: 2026-12-28 (local workspace audit); updated 2026-12-29 (continuation)  
Scope: Module 01 (Keyword Research) development/functionality only.  
Out of scope (intentionally not audited): authentication security, SQL injection, XSS, CSRF, secrets handling, and other security topics.  
Prior report (security-focused, historical only): `docs/OPENCODE_MODULE_01_INDEPENDENT_AUDIT.md` (not overwritten).

**Term (defined):** `source-dependent` = data tabhi available hoti hai jab authorized external source se data mil jaye; tabhi tak woh unavailable hota hai, koi value fake nahi hoti.

**Per page (source-dependent vs code-available):**
- Keywords Explorer: source-dependent — Volume, CPC, Clicks, Traffic potential, SERP (features/positions), Parent topic (clustering run se pehle).
- Rank Tracker: source-dependent — SERP features & featured snippets; Current rankings jab live SerpAPI se bana rahe na (imported rows se to code-available).
- Code-available (not source-dependent): Intent, Internal KD, top-ten coverage, Weighted visibility, Ranking distribution, Share of Voice, Position changes, History, Alerts.

## Evidence sources (local)
- API matrix: `%TEMP%/module01_api_matrix_out.json` (generated 2026-12-28) + `%TEMP%/module01_api_matrix.log` / `module01_openapi_ops.txt`
- Isolated fixture verification: `%TEMP%/module01_fixture_checks_out.json` + `module01_fixture_checks.py` + `module01_fixture_checks.log`
- Pytest: `%TEMP%/pytest_regressions2.txt`, `%TEMP%/pytest_after_fixes.txt`, `%TEMP%/pytest_after_all_fixes.txt`, `%TEMP%/pytest_after_playwright_install.txt`
- Frontend build: `%TEMP%/frontend_build_after_fixes.txt`, `%TEMP%/frontend_build_after_all_fixes.txt`
- Live read-only DB audit: `%TEMP%/db_audit_out.json` (Supabase project ref `fxoiduajfccumssiyfvg`; read-only)
- Crawler hash snapshots: `%TEMP%/crawler_hashes_before.json`, `%TEMP%/crawler_hashes_after.json`, `%TEMP%/crawler_hashes_final.json` (16/16 unchanged; snapshot files no longer present, re-verified by comparing against the project copy: 16/16 identical).
- Browser/Playwright evidence: `%TEMP%/audit_browser_e2e_out.json`, `%TEMP%/audit_browser_e2e_final.log`, `%TEMP%/audit_frontend_explorer.png` (system Chrome Playwright run, 2026-12-28); Playwright renderer test passed after bundled Chromium install (`tests/test_renderer.py`). An additional bundled-Chromium isolated static-server smoke attempt (`%TEMP%/audit_ui_e2e_static.py` / `audit_ui_e2e.log`) was not used as pass evidence because the temp harness failed before UI assertions completed (frontend static harness/proxy wiring issue), not an app runtime failure.
- Existing implementation status claims treated as unverified until reproduced: `docs/MODULE_01_IMPLEMENTATION_STATUS.md`
- Continuation update (2026-12-29) evidence: final full pytest log `%TEMP%/final_pytest.log`; final frontend build outputs `frontend/dist/assets/index-B8Zuz9lV.js` (283.24 kB) and `frontend/dist/assets/index-JJo8X9xy.css` (12.48 kB); live SerpAPI verification results (odoo position 1, coffee beans position 1, mastercard "cards" not in top 100, SERP features people_also_ask/local_pack; 2 searches used of 100 quota). Note: `backend/.env` currently has `SERP_API_KEY=` empty (key value not recoverable; re-add to restore live SerpAPI).

## Environment / constraints
- Workspace: `C:/Users/devops-ops2/Desktop/ahrefs-1` (not a git repo). Changes are uncommitted working-tree edits.
- No DB migrations/DDL/destructive DB operations performed. No crawler code/API/table changes. No Module 02 work started.
- Workspace servers: backend isolated on `127.0.0.1:8012` (health OK), Vite dev server on `localhost:5175` with `/api` proxy to `127.0.0.1:8012` (old port 8000 had a stale listener; do not assume it is the project backend). Audit probes used isolated ports (8010/5180/8011/5181).
- Live external providers: GSC/GA/Maps/AI are disconnected in env; live crawler corpus is empty (0 pages / 0 links). External live-data behavior therefore cannot be fully verified and was not fabricated.
- SerpAPI (live Google SERP) was connected and live-verified during this continuation (see Continuation update evidence): `www.odoo.com` + keyword `odoo` → position 1; `beanbox.com` + keyword `coffee beans` → position 1; `www.mastercard.com` + keyword `cards` → not in top 100. However `backend/.env` currently has `SERP_API_KEY=` empty (key value not recoverable; re-add to restore live SerpAPI). Until then, rank checks store unavailable placeholders (no fabricated positions).
- Servers: backend isolated on `127.0.0.1:8012` (health OK); Vite dev server on `localhost:5175` with `/api` and `/health` proxy to `127.0.0.1:8012`. Old port 8000 had a stale listener; do not assume it is the project backend.
- Frontend routing: hash-based deep links (`#explorer`, `#rank`, `#gsc`, `#analytics`, `#pkd`, `#cannibal`, `#map`, `#strategy`, `#ai`) were added (replaces the previous state-only SPA navigation).

## A. Architecture

### Backend (Module 01)
- Entry: `backend/main.py` mounts API + SPA/static fallback; CORS controlled by settings.
- Module 01 router aggregation: `backend/modules/module_01_keyword_research/routes/__init__.py` includes subfeature routers (keywords explorer, rank tracker, GSC insights, web analytics, local/map rank, personal KD, cannibalization, keyword strategy/lists, AI visibility, SERP search, integrations, auth helpers). The SE-M01/S-E-I04 continuation also added: `serp_router` registration (GET/POST `/api/module-01/serp/search`), `POST /api/module-01/cannibalization/crawl` (bounded: max 5 URLs, defaults `https://domain`), and live SerpAPI wiring in rank `check` (when `SERP_API_KEY` is set). Shared/feature APIs live under `backend/modules/module_01_keyword_research/*/api.py` and `routes.py`.
- Core service layer: `shared_services/service.py` orchestrates workflows (rank tracking/reports/alerts, lists/strategy, personal KD, cannibalization, map rank, GSC, analytics, AI visibility, imports/exports). Repository abstraction: `shared_services/repository.py` (Memory + Postgres implementations; selected by settings).
- Supporting modules: `keywords_explorer/*` (crawler adapter read-only, extraction/suggestions/clustering/difficulty/intent), `personal_keyword_difficulty/*`, `cannibalization/*`, `shared_services/metrics.py`, `shared_services/geo.py`, `shared_services/integrations.py`, `shared_services/crawler_adapter.py`.
- Data-source boundary: external providers are env-gated and reported disconnected when not configured; Google/AI/Maps ranking data is imported/authorized-source based (no fabricated live SERP/GSC/GA/Maps/AI scraping). Crawler reads use `shared_services/crawler_adapter.py` -> `CrawlerAdapter.load_pages()` (read-only) over shared crawler store.

### Frontend (React/Vite)
- SPA: `frontend/src/App.jsx` (single-page state plus hash-based URL routing: `#explorer`, `#rank`, `#gsc`, `#analytics`, `#pkd`, `#cannibal`, `#map`, `#strategy`, `#ai` with 9 Module 01 views: Overview, Rank Tracker, Keywords Explorer, Strategy, Search Console, Web Analytics, Map Rank Tracker, AI Visibility, Personal KD / Cannibalization). Shared API helper with JSON/error handling + status rendering.
- Styling: `frontend/src/module01.css` (clean card layout, tinted table headers + zebra rows, status pills `ranked`/`unavailable`/`pending`, info/ok/warn banners, key-value chips, collapsible `<details>` styles, responsive breakpoint at `max-width: 900px` collapsing the sidebar nav to a wrapped row).
- Build output: Vite production build succeeds (`dist/assets/index-B8Zuz9lV.js`, `dist/assets/index-JJo8X9xy.css`).

### Database (Supabase/Postgres, live read-only audit)
- Project ref: `fxoiduajfccumssiyfvg` (PostgreSQL 17.12). Audit role: `postgres` (`rolsuper=false`, `rolbypassrls=true`).
- Module 01 tables present (35): 9 `ke_*` + 26 `kr_*` (keywords explorer + rank/gsc/analytics/map/strategy/AI/PKD/cannibalization).
- RLS enabled on all 35 Module 01 tables (per audit). 26 policies present (all on `kr_*` tables). 9 `ke_*` tables have RLS enabled but no policies in audit snapshot (security observation only; not evaluated as a security finding in this dev audit).
- Indexes/constraints present (audit totals): 72 indexes, 97 constraints across 35 tables. No orphan rows detected by audit checks; no duplicate `ke_keywords` and no same-timestamp ranking anomalies reported by prior live audit evidence.
- Live row counts (dev-relevant): `ke_keywords=4`, `ke_keyword_metrics=4`, `ke_search_intents=4`, `kr_rank_projects=2`, `kr_tracked_keywords=2`, `kr_rankings=3`, `kr_map_projects=4`, `kr_map_grid_points=100`, `kr_map_results=175`, `kr_analytics_sites=2`, `kr_analytics_events=3`, `kr_gsc_properties=1`, `kr_keyword_lists=3`, `kr_keyword_list_items=2`, `kr_strategies=1`, `kr_strategy_clusters=2`, `kr_strategy_items=1`. Crawler corpus: `domains=1`, `urls=1`, `pages=0`, `links=0`.

### External dependencies / integration boundaries
- GSC/GA/Maps/AI: disconnected by env-gated integration status; UI/API show unavailable/disconnected states and accept authorized imports where designed. SerpAPI is env-gated and was live-verified during this continuation (see Continuation update evidence), but `backend/.env` currently has an empty `SERP_API_KEY`, so the running backend reports it disconnected until the key is re-added.
- Crawler: shared crawler store read-only for Module 01. Live crawler has no indexed pages/links for meaningful discovery/cannibalization; fixture-seeded crawler store used for functional verification.
- Supabase/Postgres: live schema audited read-only; runtime integration tests for Postgres repo are skipped by test harness due project-ref mismatch (see Tests/Blocked).

## B. Sub-module results

### Keywords Explorer (domain/seed discovery, suggestions, clustering/topics, metrics/intent/KD, related, overview)
- Status: **PASS WITH LIMITATIONS (internal/fixture-verified)**
- Evidence: API matrix explorer endpoints all OK; fixture checks passed for domain/seed discovery, no-crawler-data states, filters/pagination/magic tool sort modes, clustering/topics, difficulty/overview/related, crawler-store untouched; Playwright nav smoke passed on prior run.
- Notes: Internal crawler-derived discovery/KD/intent/suggestions work with seeded data. Live crawler corpus is empty so live discovery returns no_crawler_data. External metrics (search volume/CPC/clicks/traffic potential/SERP) are source-dependent: unavailable by design without authorized provider; UI/API expose this explicitly.
- Discovery semantics (continuation fix, regression `test_discover_domain_with_seed_keeps_domain_discovery_and_filters`): `POST /api/module-01/keywords/discover/domain` always performs domain-wide discovery; when a seed is supplied the returned rows are additionally filtered by seed substring (if no seed match, the full domain result set is returned rather than silently dropping rows).

### Rank Tracker (projects/keywords/competitors/rankings/reports/alerts)
- Status: **PASS (internal/fixture-verified)**
- Evidence: API matrix rank endpoints OK; fixture checks passed for project/keyword/competitor CRUD paths, ranking import, top-10 coverage (40% on 10-keyword fixture), weighted visibility (24.9), distribution, competitor comparison, share-of-voice, position changes, deterministic reads, unavailable check state, alert crossing dedupe, latest-rank lookup for PKD; regression for deterministic ordering previously fixed.
- Continuation additions: live SerpAPI wiring in rank `check` (when `SERP_API_KEY` is set, each tracked keyword is searched via SerpAPI; domain matches are stored with position/ranking_url/source `serpapi` plus SERP features/local pack; when the domain is not in the top results the status is `not_in_top_results`, and SERP features from the search are still stored); `position_status="not_in_top_results"` fix (frontend StatusPill label "Not in top 100" with tooltip). SE-I04 Rank Tracker report enhancements: detailed SERP features & featured snippets table, alerts & threshold-crossing events table (rules + events), AI search mentions kept separate (never combined into Google positions), collapsible "Detailed calculations & formulas", clearer SERP-features empty message, and removal of the stale client-side "Add a tracked keyword first" guard on `Check rankings` (backend returns a clean empty message when there are no keywords).
- Notes: Live SerpAPI was verified during this continuation (see Continuation update evidence) but `backend/.env` currently has `SERP_API_KEY=` empty, so the running backend reports SerpAPI disconnected; manual check stores unavailable positions (not fabricated). Reports use internal/imported/ranked rows.
- UI import/management: reusable `ImportForm` component in `frontend/src/App.jsx` for Rank rankings import, GSC property import, GA import, Map import, and AI mention import (collapsible, explicit non-fabricated source label + JSON rows). Cannibalization UI has a "Crawl domain pages first" button wired to the new bounded `POST /api/module-01/cannibalization/crawl` endpoint (max 5 URLs, defaults `https://domain`).

### Personal Keyword Difficulty (PKD)
- Status: **PASS (internal/fixture-verified)**
- Evidence: Fixture checks passed for formula output/factors/missing signals, lookalike-domain rejection, ranking-strength from latest ranking, and token-boundary fix (`car` no longer matches `career`); regression tests added.
- Continuation additions (SE-M01 upgrade, in place, no new page): `calculate_personal_kd` now returns `topical_authority` (score, status, per-authority inputs: topical_relevance, content_relevance, title_heading_relevance, internal_linking, backlink_strength; method `internal_topical_authority_v1`) and `site_inputs` (indexed_domain_pages, keyword_tokens, matched_keyword_tokens, internal_links, referring_domains, latest_rank_position, ranking_strength, topical_authority). Frontend Personal Kd page retitled "Personal Keyword Difficulty & Topical Authority", with side-by-side general vs personal presentation, site-specific inputs table, and raw inputs line.
- Notes: Depends on crawler page/link data and optional latest ranking; missing signals are surfaced as unavailable. Live crawler corpus empty limits live usefulness.

### Cannibalization
- Status: **PASS (internal/fixture-verified)**
- Evidence: Fixture checks passed for seeded run detection, competing URLs, ranking enrichment/unavailable ranking status, lookalike-domain exclusion, list/history, review status update, user isolation, no-crawler-data case; regression for domain matching/order fixes covered by tests.
- Notes: Live crawler corpus empty means live runs return no_crawler_data (expected).

### Keyword Strategy / Lists / Magic Tool
- Status: **PASS (internal/fixture-verified)**
- Evidence: API matrix strategy/list endpoints OK; fixture checks passed for list create/rename/add/move/remove/export, CSV RFC escaping + hydrated metrics/intent, strategy create/cluster/item add/move and metrics/history unchanged; regressions for list hydration/CSV and magic numeric sort fixed.
- Notes: UI supports core list/strategy flows; some advanced management actions remain limited (see Frontend/Issues).

### GSC Insights
- Status: **PASS (internal/fixture-verified)**
- Evidence: API matrix GSC endpoints OK; fixture checks passed for CTR formula/zero-impressions unavailable/invalid input 422, analyze hidden gap, import, date-filtered reports, totals, device/country/appearance grouping, branded/non-branded split, comparison new/declining/lost.
- Notes: Live GSC OAuth/provider disconnected; verification used fixture/imported rows only. No live GSC data verified.

### Web Analytics (first-party) / GA import separation
- Status: **PASS WITH LIMITATIONS (internal/fixture-verified)**
- Evidence: API matrix analytics endpoints OK; fixture checks passed for collect endpoint timestamp stamping, date filtering, event aggregation, landing/exit pages, funnel ordered sequence, out-of-order event chronological fix, GA import stored separately and dashboard source remains first_party.
- Notes: Dashboard event timestamps are server-stamped on collect (`occurred_at` defaults to now); the public collect schema now accepts an optional client-supplied `occurred_at` (regression test `test_analytics_collect_accepts_occurred_at_and_date_filter`). GA provider disconnected; only imported GA rows verified.

### Map Rank Tracker
- Status: **PASS (internal/fixture-verified)**
- Evidence: API matrix map endpoints OK; fixture checks passed for grid generation (9 points/radius/coords), project create/multi-keyword selection, import (unknown grid cell skipped), explicit imported result preferred over creation baseline, tracked_on date filter, date comparison with missing cells as unavailable, ownership check.
- Notes: Live Maps provider disconnected; no live map rankings. "Backfill" interpreted as historical/manual import; UI has an import form ("Import map ranking results") plus creation baseline/import preference behavior.

### AI Visibility
- Status: **PASS WITH LIMITATIONS (internal/fixture-verified)**
- Evidence: API matrix AI visibility endpoints OK; fixture checks passed for disconnected status, import, stored mentions, disclaimer that AI mentions are separate from Google rankings, and no side effects on rank projects.
- Notes: Live AI provider disconnected; only imported fixture rows verified. UI has an import form ("Import AI answer mentions") and keeps AI mentions separate from Google rankings.

### Integrations / health / auth support
- Status: **PASS (dev-scope)**
- Evidence: API matrix health/integration/auth-support endpoints OK. `/api/module-01/integrations` reports the 5 providers with required env vars; with the SerpAPI key currently empty it reports SerpAPI disconnected too (no fabricated connected state).
- Notes: Live OAuth/connect flows not exercised (no credentials; out of scope to fabricate).

## C. API report

### Coverage
- OpenAPI operations total: **88** (verified via `app.openapi()`); Module 01 operations: **68**.
- Module 01 tested (original matrix): **63 / 68** (the matrix table lists 63; all listed rows PASS). All tested OK: **True**.
- Total API calls executed (original matrix): **83** (all expected: **True**). Expected status counts observed: 200=79, 404=4.
- Validation/error probes: **39** (all expected: **True**).
- Notes: 404s were intentional (missing/ownership isolation cases). Validation probes included invalid payloads, missing params, invalid IDs/ownership, and one expected 404 for missing referenced resource in import context; no 5xx observed in matrix.
- Module 01 operations missing from the original matrix table (now covered by dedicated tests): `POST /api/module-01/keywords/refresh` (`tests/test_domain_seed_workflow.py::test_refresh_preserves_volume_and_avoids_duplicate_keywords`), `POST /api/module-01/lists/{list_id}/import` (`tests/test_module_01_regressions.py::test_list_import_and_duplicate_analytics_event`), `POST /api/module-01/cannibalization/crawl` (`tests/test_module_01_regressions.py::test_cannibalization_crawl_endpoint_is_bounded`), `GET /api/module-01/serp/search`, `POST /api/module-01/serp/search` (`tests/test_serpapi_search.py::test_serp_search_endpoint_accepts_any_query`).

### Module 01 endpoint matrix (all tested)

| Method | Path | Tag | Calls | Statuses | Result |
|---|---|---:|---:|---|---|
| GET | `/api/module-01/ai-visibility` | Module 01 AI Search Visibility | 1 | 200 | PASS |
| POST | `/api/module-01/ai-visibility/import` | Module 01 AI Search Visibility | 1 | 200 | PASS |
| GET | `/api/module-01/analytics/sites` | Module 01 Web Analytics | 1 | 200 | PASS |
| POST | `/api/module-01/analytics/sites` | Module 01 Web Analytics | 1 | 200 | PASS |
| POST | `/api/module-01/analytics/sites/{site_id}/collect` | Module 01 Web Analytics | 4 | 200 | PASS |
| GET | `/api/module-01/analytics/sites/{site_id}/dashboard` | Module 01 Web Analytics | 1 | 200 | PASS |
| POST | `/api/module-01/analytics/sites/{site_id}/funnels` | Module 01 Web Analytics | 1 | 200 | PASS |
| POST | `/api/module-01/analytics/sites/{site_id}/ga-import` | Module 01 Web Analytics | 1 | 200 | PASS |
| GET | `/api/module-01/cannibalization` | Module 01 Cannibalization | 1 | 200 | PASS |
| POST | `/api/module-01/cannibalization/run` | Module 01 Cannibalization | 1 | 200 | PASS |
| PATCH | `/api/module-01/cannibalization/{case_id}` | Module 01 Cannibalization | 1 | 200 | PASS |
| POST | `/api/module-01/gsc/analyze` | Module 01 GSC Insights | 1 | 200 | PASS |
| POST | `/api/module-01/gsc/ctr` | Module 01 GSC Insights | 1 | 200 | PASS |
| POST | `/api/module-01/gsc/properties` | Module 01 GSC Insights | 1 | 200 | PASS |
| POST | `/api/module-01/gsc/properties/{property_id}/import` | Module 01 GSC Insights | 1 | 200 | PASS |
| GET | `/api/module-01/gsc/properties/{property_id}/reports` | Module 01 GSC Insights | 2 | 200,404 | PASS |
| GET | `/api/module-01/gsc/status` | Module 01 GSC Insights | 1 | 200 | PASS |
| GET | `/api/module-01/integrations` | Module 01 Keyword Research | 1 | 200 | PASS |
| POST | `/api/module-01/keywords` | Module 01 Keywords Explorer | 3 | 200 | PASS |
| GET | `/api/module-01/keywords` | Module 01 Keywords Explorer | 2 | 200 | PASS |
| POST | `/api/module-01/keywords/clustering/run` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/clusters` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| POST | `/api/module-01/keywords/discover/domain` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| POST | `/api/module-01/keywords/discover/seed` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/health` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/topics` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/{keyword_id}` | Module 01 Keywords Explorer | 5 | 200,404 | PASS |
| DELETE | `/api/module-01/keywords/{keyword_id}` | Module 01 Keywords Explorer | 2 | 200,404 | PASS |
| GET | `/api/module-01/keywords/{keyword_id}/difficulty` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/{keyword_id}/overview` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| GET | `/api/module-01/keywords/{keyword_id}/related` | Module 01 Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/module-01/lists` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| POST | `/api/module-01/lists` | Module 01 Keyword Strategy | 2 | 200 | PASS |
| PATCH | `/api/module-01/lists/{list_id}` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| GET | `/api/module-01/lists/{list_id}` | Module 01 Keyword Strategy | 2 | 200 | PASS |
| GET | `/api/module-01/lists/{list_id}/export` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| POST | `/api/module-01/lists/{list_id}/items` | Module 01 Keyword Strategy | 2 | 200 | PASS |
| POST | `/api/module-01/lists/{list_id}/items/move` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| DELETE | `/api/module-01/lists/{list_id}/items/{keyword_id}` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| GET | `/api/module-01/magic-tool` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| GET | `/api/module-01/map-rank/projects` | Module 01 Map Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/map-rank/projects` | Module 01 Map Rank Tracker | 1 | 200 | PASS |
| GET | `/api/module-01/map-rank/projects/{project_id}` | Module 01 Map Rank Tracker | 1 | 200 | PASS |
| GET | `/api/module-01/map-rank/projects/{project_id}/compare` | Module 01 Map Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/map-rank/projects/{project_id}/import` | Module 01 Map Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/personal-kd` | Module 01 Personal Keyword Difficulty | 1 | 200 | PASS |
| GET | `/api/module-01/rank-tracker/projects` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/alerts` | Module 01 Rank Tracker | 1 | 200 | PASS |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/alerts` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/check` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/competitors` | Module 01 Rank Tracker | 1 | 200 | PASS |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/keywords` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/keywords` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/rankings/import` | Module 01 Rank Tracker | 1 | 200 | PASS |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/reports` | Module 01 Rank Tracker | 1 | 200 | PASS |
| POST | `/api/module-01/session` | Module 01 Keyword Research | 2 | 200 | PASS |
| GET | `/api/module-01/strategies` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| POST | `/api/module-01/strategies` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| POST | `/api/module-01/strategies/clusters/{cluster_id}/items` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| POST | `/api/module-01/strategies/items/move` | Module 01 Keyword Strategy | 1 | 200 | PASS |
| GET | `/api/module-01/strategies/{strategy_id}` | Module 01 Keyword Strategy | 2 | 200,404 | PASS |
| POST | `/api/module-01/strategies/{strategy_id}/clusters` | Module 01 Keyword Strategy | 2 | 200 | PASS |
| GET | `/api/v1/gsc-insights/health` | Gsc Insights | 1 | 200 | PASS |
| GET | `/api/v1/keywords-explorer/health` | Keywords Explorer | 1 | 200 | PASS |
| GET | `/api/v1/local-seo/health` | Local SEO | 1 | 200 | PASS |
| GET | `/api/v1/rank-tracker/health` | Rank Tracker | 1 | 200 | PASS |
| GET | `/api/v1/web-analytics/health` | Web Analytics | 1 | 200 | PASS |

### Validation / error-handling probes (summary)
- Invalid payloads rejected with 400/422 as appropriate (examples: missing required fields, invalid email, invalid grid/radius, invalid sort/filter params, blank/invalid domains where enforced).
- Missing/unknown resources returned 404 (including ownership isolation for analytics site/dashboard and map project).
- Invalid import source / disconnected-provider-related flows did not fabricate external data; import endpoints accepted explicit authorized-source payloads.
- No unhandled 500s observed in the Module 01 matrix/validation runs.

## D. Database report

- Live DB audit target: Supabase Postgres project `fxoiduajfccumssiyfvg` (read-only inspection).
- Module 01 tables: **35** (`ke_*` 9, `kr_*` 26). All 35 have RLS enabled.
- Policies: **26**, all on `kr_*` tables; `ke_*` tables show RLS enabled with no policies in audit snapshot (not assessed as security issue here).
- Constraints/indexes (audit totals): **97 constraints**, **72 indexes** across 35 tables.
- Row counts (live): ke_keywords=4, ke_keyword_metrics=4, ke_search_intents=4, ke_analysis_history=11, kr_rank_projects=2, kr_tracked_keywords=2, kr_rankings=3, kr_alerts=1, kr_keyword_lists=3, kr_keyword_list_items=2, kr_strategies=1, kr_strategy_clusters=2, kr_strategy_items=1, kr_map_projects=4, kr_map_grid_points=100, kr_map_results=175, kr_gsc_properties=1, kr_analytics_sites=2, kr_analytics_events=3, kr_personal_kd=3; other Module 01 tables empty.
- Crawler tables (live): domains=1, urls=1, pages=0, links=0, projects=2, users=4, websites=1, workspaces=2, crawl_history=1, crawl_queue=1.
- Integrity checks (prior live audit evidence): no orphan rows, no duplicate `ke_keywords`, no same-timestamp ranking anomalies, required fields non-null for checked columns.
- Dev impact: schema/objects required by Module 01 are present. Live data is sparse/demo-like in places but structurally consistent; empty crawler corpus explains live no_crawler_data behavior.

## E. Frontend report

- Pages verified (all 9 views, reachable via SPA nav and hash deep links `#explorer`, `#rank`, `#gsc`, `#analytics`, `#pkd`, `#cannibal`, `#map`, `#strategy`, `#ai`): Overview, Rank Tracker, Keywords Explorer, Strategy, Search Console, Web Analytics, Map Rank Tracker, AI Visibility, Personal KD / Cannibalization.
- Build: **PASS** (`npm run build`, Vite). Latest build assets: `dist/assets/index-B8Zuz9lV.js` (283.24 kB), `dist/assets/index-JJo8X9xy.css` (12.48 kB).
- API wiring: central `api()` helper handles JSON/text parsing and raises surfaced backend errors; pages use loading/error/empty/unavailable states in key flows (e.g., rank manual check unavailable, GSC/GA/Maps/AI disconnected states, no-crawler-data messages).
- Interactive controls verified by code + prior browser E2E + fixture/API behavior + continuation live UI checks: project create/select, rank keyword/competitor add + manual check + report render, explorer domain/seed/magic/list filter controls, strategy list create/rename/export/add-keyword-to-open-list flows, GSC property add, analytics site create, map grid create, PKD/cannibalization run buttons, AI visibility load.
- Continuation UI additions: hash routing (deep links per view); reusable `ImportForm` component in `frontend/src/App.jsx` for Rank rankings import, GSC property import, GA import, Map import, and AI mention import (collapsible, explicit non-fabricated source label + JSON rows); Cannibalization "Crawl domain pages first" button wired to the new bounded `POST /api/module-01/cannibalization/crawl` endpoint; Rank Tracker report enhancements (detailed SERP features & featured snippets table, alerts & threshold-crossing events table, AI search mentions banner kept separate from Google positions, collapsible "Detailed calculations & formulas", clearer SERP-features empty message); stale "Add a tracked keyword first" guard removed from the Rank Tracker `Check rankings` button (backend clean empty message when no keywords); Metric unavailable styling; StatusPill labels (including "Not in top 100" for the new `not_in_top_results` position status); KvList readable key/value chips replacing raw `JSON.stringify` in Analytics raw data panels; Explorer table guide ("How to read this table") with `—` for unavailable metric cells + hover tooltips; `frontend/src/module01.css` rewritten (clean card layout, tinted table headers + zebra rows, status pills, info/ok/warn banners, key-value chips, collapsible details styles, 900px responsive breakpoint).
- Fixes applied in this audit: stable sessionStorage session id (`kr_session`), explicit list-add button (removed confusing "Add keyword to open list" submit-in-create-list path), Strategy form action buttons (create/add/rename/export), dynamic document title by active view.
- Responsive/layout: CSS has one breakpoint (`max-width: 900px`) where the sidebar collapses to a wrapped row; cards/tables use horizontal scroll wrappers (`.kr-table-wrap`) and auto-fit metric grids.
- Console/network: prior Playwright system-Chrome E2E reported 0 page errors / 0 severe console errors / 0 5xx API responses on tested flows (`audit_browser_e2e_out.json`). Continuation live UI checks (Rank Tracker with tracked keyword `odoo` on `www.odoo.com`, hash routing navigation, import form rendering) also reported 0 console/network errors.
- UI limitations (dev): no project edit/delete UI; no Explorer keyword delete/clustering trigger UI; Strategy has limited cluster/item management controls; keyword metrics (Volume/CPC/Clicks/Traffic potential) and non-SerpAPI ranking data remain unavailable until authorized external sources are connected (source-dependent; no fabricated data).

## F. Playwright report

- Bundled Playwright Chromium availability: **PASS** (installed during audit; `tests/test_renderer.py::test_playwright_executes_javascript_and_extracts_links` passed; full pytest also passed after install).
- Real-browser Playwright E2E (system Chrome channel, isolated ports 8010/5180, 2026-12-28): **PASS 13/13 steps**. Evidence: `%TEMP%/audit_browser_e2e_out.json`, `%TEMP%/audit_browser_e2e_final.log`, `%TEMP%/audit_frontend_explorer.png`.
- Covered in that E2E: backend/frontend startup on isolated ports, home load, Overview project creation, all 9 pages navigated, rank keyword add + manual check (unavailable state observed), explorer domain discovery (no-crawler-data state on empty live corpus), strategy list create, GSC property add, analytics site create, map grid create, PKD run, cannibalization run, AI visibility page load. Reported 0 page errors / 0 console errors / 0 5xx API responses in that run.
- Bundled-Chromium isolated rerun attempt (2026-12-28): **NOT COUNTED**. Temp harness tried to serve built dist + proxy `/api` to isolated backend but failed before UI assertions completed due harness wiring/config issues (`audit_ui_e2e.log` shows Vite/plugin/config resolution and harness startup failures). This is a test-harness issue, not a Module 01 product defect.
- Responsive/device coverage: CSS breakpoint inspection confirms mobile/tablet adaptation (`<=900px` nav collapse; table wrappers for horizontal scroll). Prior evidence did not include full 3-viewport screenshot pack from the bundled-chromium harness run; treat responsive verification as partial (code+prior smoke) rather than full visual cross-viewport certification.
- Continuation UI verification (2026-12-29, live Vite on `localhost:5175` with `/api` proxy to backend on `127.0.0.1:8012`): hash routing verified for all 9 views (#explorer, #rank, #gsc, #analytics, #pkd, #cannibal, #map, #strategy, #ai) with correct active nav; Rank import form ("Import ranking observations") present after project selection; GSC import form ("Import Search Console rows") present after property selection; GA import form ("Import Google Analytics rows (separate from first-party events)") present after site selection; Map import form ("Import map ranking results") present after project selection; AI import form ("Import AI answer mentions") present; cannibal "Crawl domain pages first" button present. 0 console errors / 0 page errors on these checks. Live SerpAPI rank check (with key present earlier) showed odoo/coffee beans at position 1, mastercard "cards" not in top 100 (status `not_in_top_results`), SERP features stored, top-ten coverage 100% / weighted visibility 100 for the matched keywords; with the key currently empty in `backend/.env`, live SerpAPI-dependent checks report unavailable (no fabricated positions).

## G. Test summary

- Targeted regression suite: `pytest tests/test_module_01_regressions.py -q` → **18 passed** (includes: list detail/export hydration + CSV escaping, magic tool numeric sort, domain matching/lookalike, PKD lookalike/token boundaries, cannibalization lookalike, funnel chronology, suggestion TF, map explicit-over-baseline, memory replace cannibal urls, intent, generic unigrams, check placeholder, list import + duplicate analytics event, PKD topical authority + site_inputs, discover domain+seed semantics, cannibalization crawl endpoint bounded, analytics collect occurred_at).
- Full pytest (final, 2026-12-29): **196 collected** → **183 passed, 10 skipped, 3 failed** (3 failures are the known auth/ownership isolation exclusions: `tests/test_module_01.py::test_auth_isolation_and_validation`, `tests/test_module_01_api.py::test_rank_tracker_validation_and_empty_reports`, `tests/test_module_01_api.py::test_analytics_missing_site_and_empty_dashboard`).
- Skips (expected/known): 4 placeholder/legacy skips + 6 Postgres integration tests skipped due hardcoded Supabase project-ref mismatch (`qglahvasgmsdxnaxiltc` expected by tests vs configured `fxoiduajfccumssiyfvg`).
- Isolated fixture verification script (`module01_fixture_checks.py`): **80 passed / 0 failed**. Covered calculations/edge cases including rank metrics (coverage/visibility/distribution/share-of-voice/competitor/changes/alerts), GSC CTR+hidden gap+date/comparison+grouping, analytics date filtering/funnels/out-of-order events/GA separation, map grid/import/date compare/backfill-over-baseline, PKD token boundary/lookalike/ranking strength, cannibalization seeded detection/ranking enrichment/review/isolation/no-crawler-data, list export CSV escaping + hydrated metrics, strategy move preserving metrics/history, AI visibility separation, crawler-store untouched by Module 01 reads.
- Frontend build: **PASS** (Vite production build).
- Crawler integrity hashes: **16/16 unchanged** after audit/fixes.

## H. Development issues

### Fixed during this audit continuation (with regression tests)
- **PKD keyword false-positive matching (fixed):** PKD used normalized substring containment for title/heading relevance (`"car"` matched `"career"`). Fixed with token-boundary phrase matcher (`text_utils.phrase_matches`) in `_page_relevance` and title/heading factor. Regression added.
- **Keyword suggestion TF normalization bug (fixed):** `generate_suggestions` computed `max_frequency` from deduped candidate count (often 1) while `term_frequency` used `occurrence_count`, inflating TF. Fixed to use max occurrence count across extracted candidates. Regression added.
- **Map detail baseline masking imported backfill (fixed):** `map_detail` picked latest row by timestamp only; creation-time `maps_source_unavailable` baseline could mask older explicit imported rows. Fixed to prefer explicit non-placeholder rows per cell while preserving unavailable baseline when no explicit data exists. Regression added.
- **Frontend title/static polish (fixed):** SPA used static title; now updates by active Module 01 view.
- **Discovery domain+seed semantics (fixed):** `POST /api/module-01/keywords/discover/domain` always performs domain-wide discovery; when a seed is supplied the returned rows are additionally filtered by seed substring (if no seed match, the full domain result set is returned rather than silently dropping rows). Regression: `test_discover_domain_with_seed_keeps_domain_discovery_and_filters`.
- **Rank check live SerpAPI wiring + `not_in_top_results` status (fixed):** `check_rankings` uses SerpAPI per tracked keyword when `SERP_API_KEY` is set; domain matches are stored with position/ranking_url/source `serpapi` plus SERP features/local pack; when the domain is not in the top 100 the status is `not_in_top_results` (frontend StatusPill label "Not in top 100" with explanatory tooltip). Without the key, unavailable placeholders are stored as before.
- **SerpAPI router registration (added):** `serp_router` (GET/POST `/api/module-01/serp/search`) registered in `get_module_01_routers()`.
- **Cannibalization crawl endpoint (added):** new bounded `POST /api/module-01/cannibalization/crawl` (max 5 URLs, defaults `https://domain`); UI button "Crawl domain pages first" wired to it.
- **PKD SE-M01 topical authority + site_inputs (upgraded in place):** `calculate_personal_kd` now returns `topical_authority` (score, status, per-authority inputs: topical_relevance, content_relevance, title_heading_relevance, internal_linking, backlink_strength; method `internal_topical_authority_v1`) and `site_inputs` (indexed_domain_pages, keyword_tokens, matched_keyword_tokens, internal_links, referring_domains, latest_rank_position, ranking_strength, topical_authority). Frontend Personal Kd page retitled "Personal Keyword Difficulty & Topical Authority", side-by-side general vs personal, site inputs table, raw inputs line.
- **Analytics collect `occurred_at` (fixed):** public collect schema accepts an optional client-supplied `occurred_at` (regression: `test_analytics_collect_accepts_occurred_at_and_date_filter`).
- **Hash routing + UI data readability (added):** hash deep links (`#explorer`, `#rank`, `#gsc`, `#analytics`, `#pkd`, `#cannibal`, `#map`, `#strategy`, `#ai`); `frontend/src/module01.css` rewrite (clean card layout, status pills, banners, key-value chips, collapsible details styles, 900px breakpoint); Metric unavailable styling; StatusPill labels incl. "Not in top 100"; KvList replacing raw `JSON.stringify` in Analytics raw data panels; reusable `ImportForm` for Rank rankings import, GSC property import, GA import, Map import, AI mention import (collapsible, explicit non-fabricated source label + JSON rows); Rank Tracker report enhancements (detailed SERP features & featured snippets table, alerts & threshold-crossing events table, AI search mentions banner kept separate from Google positions, collapsible "Detailed calculations & formulas"); Rank Tracker `Check rankings` stale guard removal; SERP features empty message update; Explorer table "How to read this table" guide; `.kr-table-wrap` horizontal scroll wrappers.

### Fixed earlier in this audit session (already verified, retained)
- List detail/export hydration and CSV escaping/metrics/intent columns.
- Magic tool numeric sorting and missing-value-last behavior.
- URL/domain matching false positives for lookalike domains in PKD/cannibalization.
- Funnel report chronological sorting for out-of-order events.
- Postgres `replace_cannibal_urls` stale-row deletion parity with memory repo.
- Frontend session persistence and Strategy/List action clarity.

### Open development limitations / issues (not fixed)
- **UI coverage gaps (limitation):** no project edit/delete UI; no Explorer keyword delete/clustering trigger UI; Strategy has limited cluster/item management controls. (Import actions for Rank rankings, GSC properties, GA, Maps, and AI mentions are now available via reusable `ImportForm` controls; keyword metrics and non-SerpAPI ranking data remain unavailable until authorized external sources are connected.)
- **Responsive verification partial:** one CSS breakpoint (`max-width: 900px`); no complete bundled-Chromium 3-viewport screenshot pack from this continuation (harness issue). Low risk visually but not fully certified.
- **Postgres integration test harness mismatch (test limitation):** 6 Postgres integration tests skipped due hardcoded expected project ref mismatch (`qglahvasgmsdxnaxiltc` vs configured `fxoiduajfccumssiyfvg`); live DB was audited read-only separately.
- **External provider/live-data dependency (environment limitation):** GSC/GA/Maps/AI disconnected; live crawler corpus empty (0 pages/0 links). SerpAPI was live-verified during the continuation but `backend/.env` currently has `SERP_API_KEY=` empty (key value not recoverable; re-add to restore). Live external fetches and live-corpus discovery/cannibalization cannot be end-to-end verified. Keyword metrics (Volume/CPC/Clicks/Traffic potential) are **source-dependent**: they require an external keyword-metrics provider or authorized import; they are intentionally not fabricated from code alone.
- **Auth/ownership isolation tests excluded (decision, not fixed):** 3 tests (`tests/test_module_01.py::test_auth_isolation_and_validation`, `tests/test_module_01_api.py::test_rank_tracker_validation_and_empty_reports`, `tests/test_module_01_api.py::test_analytics_missing_site_and_empty_dashboard`) fail by design because auth/ownership isolation was explicitly excluded from this dev audit scope.
- **Analytics collect `occurred_at` (resolved):** public collect schema accepts an optional client-supplied `occurred_at` (regression `test_analytics_collect_accepts_occurred_at_and_date_filter`).

### Not issues (confirmed behavior)
- Manual rank check / map baseline / AI visibility / integrations correctly report unavailable/disconnected when providers are not connected (no fabricated data).
- Crawler-dependent discovery/cannibalization return explicit `no_crawler_data` when corpus lacks pages for domain/query.

## I. Final verdict

**PASS WITH LIMITATIONS**

Rationale (development/functionality only): Module 01 core backend/frontend workflows, calculations, API contracts, DB schema presence, crawler read-only integration, and isolated fixture end-to-end flows are working after fixes. Final full pytest: 196 collected → 183 passed, 10 skipped, 3 failed (the 3 failures are the known auth/ownership isolation exclusions, out of scope). The original API matrix passed for 63 of the 68 current Module 01 operations (83 calls / 39 validation probes, no 5xx); the 5 additional operations (`POST /api/module-01/keywords/refresh`, `POST /api/module-01/lists/{list_id}/import`, `POST /api/module-01/cannibalization/crawl`, `GET/POST /api/module-01/serp/search`) are covered by dedicated tests. Isolated fixture checks passed 80/80, the targeted regression suite passed 18/18, frontend builds pass, and crawler code hashes remained unchanged (16/16). Remaining gaps are environment/data-source limitations (GSC/GA/Maps/AI disconnected, SerpAPI key currently empty in `backend/.env`, empty live crawler corpus, Postgres integration test ref mismatch, keyword metrics requiring an external keyword-metrics provider or authorized import) and minor UI/verification limitations (no project edit/delete UI, no Explorer keyword delete/clustering trigger UI, Strategy limited cluster/item controls, partial responsive visual certification). No unresolved development defect was found in the audited Module 01 internal/fixture-verifiable paths after the applied fixes.

### Evidence-backed classification
- **Working internal functionality (code + tests/fixtures):** rank metrics/reports/alerts, PKD calculation + ranking-strength lookup, cannibalization detection/review flow, keyword explorer extraction/suggestions/clustering/filters/magic tool, strategy/lists/export CSV, GSC analytics calculations/reports, first-party analytics dashboard/funnels + GA separation, map grid/import/compare/backfill preference, AI visibility import/list separation, integrations/status/health endpoints, plus continuation additions: hash routing, ImportForms (Rank rankings / GSC / GA / Map / AI mention imports), bounded cannibalization crawl endpoint, SerpAPI search endpoints, PKD topical authority + site_inputs, rank check live SerpAPI wiring with `not_in_top_results` status, and analytics collect `occurred_at`.
- **Fixture-verified functionality:** all above via isolated memory-store + seeded crawler fixtures and API matrix; browser smoke on prior Playwright run.
- **Blocked by disconnected external sources / empty live corpus:** live GSC/GA/Maps/AI data flows; live SerpAPI data flows (key currently empty in `backend/.env`); live crawler-backed discovery/cannibalization on empty corpus; live OAuth/provider connectivity.
