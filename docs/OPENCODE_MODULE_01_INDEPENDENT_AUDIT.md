# Module 01 — Keyword Research Platform: Independent Audit Report

**Audit date:** 2026-12-28  
**Audited scope:** Module 01 (backend, frontend, APIs, live Supabase database, calculations, security, crawler regression)  
**Report location:** `docs/OPENCODE_MODULE_01_INDEPENDENT_AUDIT.md`

**Final verdict: FAIL**

The platform implements a broad, mostly functional Module 01 feature set and preserves the protected crawler, but it is not acceptable as production-ready. A critical unauthenticated session-impersonation path, unauthenticated Keywords Explorer mutations/deletion, unauthenticated analytics event injection, live database RLS/grant drift, and a non-green test suite block a pass.

---

## A. Executive Summary and Verdict

### Verdict: FAIL

Module 01 was independently inspected, exercised against isolated test fixtures and real browser flows, and checked against the live configured Supabase database read-only. The prior implementation-status document (`docs/MODULE_01_IMPLEMENTATION_STATUS.md`) was treated as unverified. Its claimed “136 passed / 0 failed / live Chromium” test result was **not reproduced**: the actual full-suite baseline was **135 passed, 1 failed, 10 skipped**, and the repeated baseline added a flaky alert test failure (**134 passed, 2 failed, 10 skipped**). After safe remediation, the full suite finishes at **135 passed, 1 failed, 10 skipped**; the remaining failure is the missing bundled Playwright browser. A separate real-browser E2E run using installed system Chrome passed **13/13 steps** across all 9 pages with zero console, page, HTTP, or failed-request errors.

### Why the verdict is FAIL

1. **Critical — open session impersonation.** `POST /api/module-01/session` accepts any email, finds or creates that user, and returns a valid bearer JWT without password, OAuth, or any credential check. Two calls with `victim@example.com` and `VICTIM@example.com` returned the same user ID and a token accepted by protected Rank Tracker routes (`HTTP 200`). See `CRIT-01`.
2. **High — unauthenticated Keywords Explorer access.** All 13 `/api/module-01/keywords*` operations lack `require_user`. Unauthenticated create, list, delete, domain/seed discovery, and clustering calls returned `HTTP 200`; unauthenticated deletion removed a keyword and reported cascade behavior. See `HIGH-01`.
3. **High — unauthenticated analytics event injection.** `POST /api/module-01/analytics/sites/{site_id}/collect` writes events for any existing site UUID without authentication or a scoped site key; verified with no bearer token. See `HIGH-02`.
4. **Medium — live RLS/security drift.** All 35 Module 01 tables have RLS enabled, but the 9 `ke_*` tables have **zero policies** while retaining full `anon`/`authenticated` grants. No repository SQL migration creates those `ke_*` RLS/policy settings. `kr_metric_history` has a `SELECT` policy with `USING (true)` for every authenticated user. See `MED-01`.
5. **Medium — remaining correctness defects.** Domain/keyword matching uses substring checks that can include unrelated domains or keywords; suggestion relevance computes term frequency against a deduplicated candidate count; map creation’s unavailable baseline row can mask backfilled older historical imports in the untargeted latest view. Several API validation and unhandled-500 defects were fixed during this audit; these remaining items are documented in Section I.
6. **Test-suite limitations.** 146 tests were collected: 62 direct Module 01 tests (all passing after fixes), 74 crawler/shared tests (73 pass, 1 fail), 4 skipped placeholder tests, and 6 skipped PostgreSQL integration tests. The 6 PostgreSQL tests self-skip because the test contract expects project ref `qglahvasgmsdxnaxiltc` while the configured/live project is `fxoiduajfccumssiyfvg`.
7. **Live external integrations are disconnected/unimplemented.** GSC, GA, SERP ranking, Google Maps ranking, and AI visibility providers all report `connected=false` with missing credentials. The implementation honestly stores unavailable/null values instead of inventing data, but none of these external capabilities is live-verified.

### Domain status matrix

| Domain | Status | Summary |
|---|---|---|
| Architecture and Module 01 isolation | **VERIFIED** | 7 architecture tests pass; router registration and import boundaries confirmed. |
| Crawler protection and integrity | **VERIFIED** | 16/16 protected crawler file hashes unchanged before/after; no crawler source, route, or table modified. |
| Live database structural integrity | **VERIFIED** | 35 Module 01 tables, 45 FKs, 35 PKs, 17 unique constraints, 72 indexes, 0 orphan rows; migration 005/006/007 objects present. |
| Live database RLS and grants | **FAILED** | 9 `ke_*` tables RLS-enabled with zero policies and broad `anon`/`authenticated` grants; `kr_metric_history` open read policy; migration drift. |
| Authentication and authorization | **FAILED** | Critical session impersonation; unauthenticated explorer writes/delete; unauthenticated analytics collection. Ownership checks on protected routes otherwise work (403/404). |
| Keywords Explorer (AH-I03) | **PARTIALLY VERIFIED** | Functional CRUD, discovery no-crawler behavior, filters, clustering, overview; no authentication; suggestion TF defect. |
| Rank Tracker (AH-I04/SE-I04) | **PARTIALLY VERIFIED** | Project/keyword/competitor/alerts/import/reports work; deterministic tie fix; import validation fixed; live ranking source blocked/unavailable. |
| GSC Insights (AH-I09) | **PARTIALLY VERIFIED** | Supplied-row analysis/import/report, hidden-query handling, CTR formula work; input-validation fixes applied; live GSC `NOT IMPLEMENTED` / `BLOCKED`. |
| Web Analytics (AH-I09) | **PARTIALLY VERIFIED** | First-party site/event/dashboard/funnel pipeline works; collection endpoint unauthenticated; live GA `NOT IMPLEMENTED` / `BLOCKED`. |
| Personal Keyword Difficulty (SE-M01) | **PARTIALLY VERIFIED** | Distinct internal calculation, missing signals, and recommendation string verified; substring matching defect open. |
| Cannibalization (SE-M02) | **PARTIALLY VERIFIED** | No-data/no-crawl behavior verified; detection tests pass; live DB has no indexed pages; substring matching defect open. |
| Map Rank Tracker (SE-M07) | **PARTIALLY VERIFIED** | Grid, import, detail, compare, unavailable-state messaging work; validation fixed; historical-backfill masking bug open; live maps blocked. |
| Keyword Strategy Builder and lists (SE-I03) | **PARTIALLY VERIFIED** | Full list/strategy workflow, search, CSV export, cluster item moves verified in browser; multiple validation/500 defects fixed. |
| AI Search Visibility | **PARTIALLY VERIFIED** | Unavailable status, disclaimer, and supplied-import contract exist; live AI visibility `NOT IMPLEMENTED` / `BLOCKED`. |
| Frontend build and browser E2E | **VERIFIED** | Vite build succeeds; 13/13 browser steps across all 9 pages; zero console/page/HTTP errors. |
| Automated tests | **FAILED** | 1 failed (missing Playwright browser), 10 skipped (4 placeholders + 6 PostgreSQL integration tests). |
| Live external integrations (GSC/GA/SERP/Maps/AI) | **NOT IMPLEMENTED** | All five providers report disconnected; no live source connected. |

---

## B. Audit Scope, Methodology, Constraints, and Evidence

### Scope

- Architecture, routing, configuration, authentication, error handling, and Module 01 package boundaries.
- Every Module 01 OpenAPI endpoint, including method, path, authentication requirement, ownership behavior, validation, and error handling (68 operations total).
- Complete live Supabase catalog and data audit: tables, rows, columns/constraints, foreign keys, indexes, RLS flags, policies, grants, migration checks, orphan checks, and data hygiene.
- Module 01 algorithms and calculation paths: Keywords Explorer, KD/intent, ranking import/alerts, GSC/CTR, Web Analytics, Personal KD, Cannibalization, Map Rank, lists/strategy, AI visibility.
- Frontend source, production build, and real-browser flows on all 9 pages.
- Crawler regression checks, including protected-file SHA-256 hashes and crawler/shared tests.

### Method

1. Full source inspection of Module 01 backend packages, frontend `src/`, app wiring, config, shared auth/store/adapter code, and migrations 003–007.
2. OpenAPI operation inventory (68 operations: 63 under `/api/module-01/*`, 5 under `/api/v1/*-health`).
3. Read-only live Supabase audit script using catalog queries and `COUNT(*)`/data-integrity checks against project ref `fxoiduajfccumssiyfvg`. No DDL/DML was executed against the live database.
4. Isolated memory-mode API probe (`USE_MEMORY_STORE=true`, live DB/Supabase settings blanked, test-only JWT secret) using FastAPI `TestClient` with raised server exceptions disabled to observe HTTP responses.
5. Full pytest baseline before fixes and full pytest plus targeted Module 01 suite after fixes.
6. Frontend production build in `frontend/`.
7. Real-browser Playwright E2E using **installed system Chrome** (`channel="chrome"`) against an isolated memory-mode backend on `127.0.0.1:8010` and an isolated temporary-config Vite server on `127.0.0.1:5180`. Existing workspace servers on ports 8000 and 5173 were left untouched; isolated 8010/5180 servers were stopped after testing.
8. Protected crawler SHA-256 hashes recorded before any testing and recomputed after all testing.

### Constraints observed

- No live crawl was started and no production data was fabricated.
- No secrets, connection strings, or `.env` contents were printed.
- No destructively applied database migrations; database remediation is proposed only.
- No Module 02 work.
- Safe, non-destructive fixes were limited to Module 01 source code clearly within scope; no frontend source, crawler file, table, or route path was changed. The build regenerated only generated `frontend/dist` output.

### Evidence artifacts (temporary audit workspace)

| Artifact | Purpose |
|---|---|
| `crawler_hashes_before.json`, `crawler_hashes_after.json` | Protected crawler SHA-256 before/after evidence (16 files, identical). |
| `db_audit.py`, `db_audit_out.json` | Read-only live Supabase audit results. |
| `audit_probe.py`, `audit_probe_out.json`, `audit_probe_out_postfix.json` | Isolated memory-mode API probes before and after remediation. |
| `audit_browser_e2e.py`, `audit_browser_e2e_out.json`, `audit_browser_e2e_final.log`, `audit_frontend_explorer.png` | Real-browser E2E evidence. |
| `pytest_final_audit.txt` | Final full test run output including skip reasons. |
| `start_audit_backend_8010.ps1`, `audit_vite.config.mjs` | Isolated server configurations used for browser verification. |

---

## C. Architecture and Static Review

### Architecture

Module 01 is organized under `backend/modules/module_01_keyword_research/` into feature packages:

- `keywords_explorer/` — keyword CRUD, domain/seed discovery, clustering, difficulty, suggestions, text utilities.
- `rank_tracker/` — rank projects, tracked keywords, competitors, rankings import, alerts, reports.
- `gsc_insights/` — properties, supplied-row analysis/import, reports, CTR.
- `web_analytics/` — analytics sites, event collection, dashboards, funnels, GA import shell.
- `personal_keyword_difficulty/` — personal KD calculation.
- `cannibalization/` — cannibalization detection and case review.
- `map_rank_tracker/` — local grid projects, map ranking import, detail, date comparison.
- `keyword_strategy/` — keyword lists, CSV export, strategy clusters/items, magic tool.
- `ai_visibility/` — AI visibility status and supplied-import shell.
- `shared_services/` — repository (memory and PostgreSQL), services, auth, errors, integrations, metrics.
- `routes/` — session and integration routes.

The frontend is a React/Vite single-page application in `frontend/src/` with all 9 Module 01 pages rendered by `App.jsx`, calling the `/api/module-01/*` endpoints through a shared API helper.

### API surface and authentication split

- OpenAPI route count: **68** operations.
  - **63** under `/api/module-01/*` and **5** legacy `/api/v1/*-health` endpoints.
  - **45** require a bearer JWT via `require_user`.
  - **23** are unauthenticated: 5 health endpoints, 13 Keywords Explorer module routes, `POST /api/module-01/session`, `GET /api/module-01/integrations`, `GET /api/module-01/magic-tool`, `POST /api/module-01/gsc/ctr`, and `POST /api/module-01/analytics/sites/{site_id}/collect`.
- Routers are registered normally from `main.py`. The 7 architecture tests pass, including package layout, shared-layer isolation, no circular Module 01 imports, FastAPI registration, and absence of legacy Module 01 feature packages.
- Ownership checks on protected routes generally behave correctly:
  - Rank Tracker project resources for another user return `403 {"detail":"You do not own this project"}` (verified for reports, keywords, check, alerts).
  - Lists and strategy resources owned by another user return `404` (`List not found`, `Strategy not found`).
  - GSC reports for another user’s property return `404` (`GSC property not found`).
  - Map project detail for another user returns not found (ownership enforced).
  - Strategy cluster add to another or missing strategy previously raised an uncaught server error; now returns `404`.

### Integration configuration

`integration_status()` reports all five external providers disconnected with missing credentials and an explicit “No external data is fetched or invented” detail:

- `google_search_console`: requires `GSC_CLIENT_ID`, `GSC_CLIENT_SECRET`, `GSC_REFRESH_TOKEN`.
- `google_analytics`: requires `GA_CLIENT_ID`, `GA_CLIENT_SECRET`, `GA_REFRESH_TOKEN`.
- `serp_rankings`: requires `SERP_PROVIDER`, `SERP_API_KEY`.
- `google_maps_rankings`: requires `MAPS_RANK_PROVIDER`, `MAPS_RANK_API_KEY`.
- AI visibility provider: disconnected, missing-credentials detail.

All source-availability checks return false; ranking checks store unavailable positions and map grids store unavailable cells rather than fabricating rankings.

### Critical security review findings

- `shared_services/auth.py::create_session` normalizes an arbitrary email, finds or creates the user via `upsert_user`, and immediately issues a JWT via `create_access_token`. There is no credential or secret verification. The route `POST /api/module-01/session` exposes this directly. This is exploitable for cross-account impersonation whenever an email is known.
- `keywords_explorer/routes.py` defines `module_router` endpoints with no `Depends(require_user)` at all. Global keyword catalog deletion cascades into lists, strategy items, and metric history, and sets tracked-keyword links to null through live database FKs.
- `web_analytics/api.py` collection route calls `collect_analytics_event` without authentication and validates only that the site UUID exists and `event_name` is present. Any caller who knows or obtains a site UUID can inject events.
- `GET/POST/PATCH` patterns on other modules generally use `Depends(require_user)` and ownership checks; see Section F for endpoint-level detail.

---

## D. Crawler Protection and Regression Audit

### Protected-file hash verification

All 16 protected crawler files under `backend/shared/crawler/` were hashed before testing and again after all edits/tests. **Result: 16 matched, 0 mismatched.** No crawler source file, crawler route, crawler-owned table, or storage was modified during the audit.

| File | Bytes | SHA-256 (before = after) |
|---|---:|---|
| `backend/shared/crawler/assets.py` | 4256 | `41399565D4A03F8011B39D166316A3D0DA8F9DE25DDD7ED0BDE8B3B554DD185C` |
| `backend/shared/crawler/crawl_manager.py` | 15137 | `E4B3F58ADF1FD71410A3BA9C75AF97DA0F53DBCCEDBB0AEF48E27138D956CFA4` |
| `backend/shared/crawler/data_reuse.py` | 2241 | `32872DB264B2807C224CE04F7FA73374B1C5093F6D762081A8D3CBAABE460BAC` |
| `backend/shared/crawler/fetcher.py` | 17397 | `E06FD1BC5363E33161C1EF995C669B401E24CE7EEC1C339FBA89282FC7DAE171` |
| `backend/shared/crawler/models.py` | 3314 | `B1B3CECC6BA049C964F06BF7F31D3A76B1DDE74EB419488DD58A730E20E9B738` |
| `backend/shared/crawler/parser.py` | 3923 | `1233995B4A8A16A82489340749D264A9D8BC32D65E20820B9ED6A7195530E943` |
| `backend/shared/crawler/pinned_transport.py` | 4056 | `E86EA51DCE4D270701ADB49F616C64CAC78901563A6A1CAF294435EBDE3EB44A` |
| `backend/shared/crawler/renderer.py` | 7079 | `E2E82A9B1AD556B6E5790B7DDED2A1FBA99CBD77131FEB5BE47358F7FD7C5A42` |
| `backend/shared/crawler/robots.py` | 10245 | `4AA9ED806907FBEFD254DAAE5CAD685FF7962B45D70B2F9E24BFB7096DD855FA` |
| `backend/shared/crawler/runtime.py` | 1401 | `BAC4F6360F281EEC12FBC4A274FAE6E4066C29978F049990198F96987295E3D6` |
| `backend/shared/crawler/safety.py` | 4278 | `995F69F47D60A70DEECC264F6048C0D450C7094FE4A0EB591D5F9CCCC536932B` |
| `backend/shared/crawler/scheduler.py` | 3940 | `EB647BD72A02890CF05457A7EBE156A084E4DC76FA416962832A408F5039A65D` |
| `backend/shared/crawler/statuses.py` | 941 | `D63A3D0C3BEFD2DBF51E04C6C9658BE3E521FBF2E1E236E66B21676EDA35DBCF` |
| `backend/shared/crawler/store.py` | 41627 | `AD30FBDDF2363B4E2DE1BFFCC4B9C22364BA8085369624DC2A982420AE4218FF` |
| `backend/shared/crawler/url_discovery.py` | 6010 | `916BCAD5A13FE9B6EBD89206DC6A11D27736A059972135AFDECE9AE3D06B0EBA` |
| `backend/shared/crawler/url_normalizer.py` | 4902 | `F91F10BC20E6BD74E0850ED89D330A43B7B5D6C9484C90F87DFEC46B6FFD2495` |

### Crawler and shared test results

- 74 crawler/shared tests collected: **73 passed, 1 failed, 0 skipped**.
- Passing coverage includes SSRF/DNS pinning, robots handling, fetcher behavior, parser, URL normalization, robots.txt policy, safety checks, scheduler/cancellation, site audit, data reuse, global crawler, assets, crawler regressions, and 4 of 5 renderer tests.
- The single failure is `tests/test_renderer.py::test_playwright_executes_javascript_and_extracts_links`: Playwright launch fails because the bundled executable is missing at `C:\Users\devops-ops2\AppData\Local\ms-playwright\chromium_headless_shell-1260\chrome-headless-shell-win64\chrome-headless-shell.exe`. This is an environment/test-dependency failure, not a Module 01 source regression. Real-browser Module 01 E2E was independently verified with installed system Chrome.

---

## E. Live Database Audit

### Connection and catalog summary

- Live configured project ref: `fxoiduajfccumssiyfvg`.
- Audit connection database role: `postgres`, `rolsuper=false`, `rolbypassrls=true` (catalog inspection only; no mutations executed).
- PostgreSQL version: `PostgreSQL 17.12 on x86_64-pc-linux-gnu`.
- Module 01 tables: **35** — 9 `ke_*` Keywords Explorer tables and 26 `kr_*` Module 01 tables.
- Constraints: **45 foreign keys**, **35 primary keys**, **17 unique constraints** (97 total constraints across Module 01 tables).
- Indexes: **72** across Module 01 tables.
- Foreign-key orphan check: **0 orphans** (`orphan_counts={}`).
- Migration checks: columns/indexes/constraints expected from migrations 005, 006, and 007 are present (`kr_map_projects.keywords`, `kr_gsc_properties.last_total_clicks`, `kr_gsc_properties.last_total_impressions`, cannibal composite unique, `kr_metric_history` index, etc.).
- Extensions observed: `pg_stat_statements`, `pgcrypto`, `plpgsql`, `supabase_vault`, `uuid-ossp`.

### Tables, rows, RLS, policies, indexes, and FKs

All 35 Module 01 tables have RLS enabled; none has forced RLS. All 26 `kr_*` tables have exactly 1 policy (25 `ALL` owner policies plus `kr_metric_history` SELECT policy). All 9 `ke_*` tables have **0 policies**.

| Table | Rows | RLS | Forced | Policies | Indexes | FKs |
|---|---:|---|---|---:|---:|---:|
| `ke_analysis_history` | 11 | Yes | No | 0 | 2 | 0 |
| `ke_cluster_assignments` | 0 | Yes | No | 0 | 4 | 2 |
| `ke_clusters` | 0 | Yes | No | 0 | 3 | 0 |
| `ke_keyword_metrics` | 4 | Yes | No | 0 | 2 | 1 |
| `ke_keyword_sources` | 0 | Yes | No | 0 | 5 | 4 |
| `ke_keyword_suggestions` | 0 | Yes | No | 0 | 3 | 1 |
| `ke_keywords` | 4 | Yes | No | 0 | 5 | 0 |
| `ke_parent_topics` | 0 | Yes | No | 0 | 2 | 1 |
| `ke_search_intents` | 4 | Yes | No | 0 | 3 | 1 |
| `kr_ai_mentions` | 0 | Yes | No | 1 | 1 | 2 |
| `kr_alert_events` | 0 | Yes | No | 1 | 1 | 2 |
| `kr_alerts` | 1 | Yes | No | 1 | 1 | 2 |
| `kr_analytics_events` | 3 | Yes | No | 1 | 2 | 1 |
| `kr_analytics_funnels` | 0 | Yes | No | 1 | 1 | 1 |
| `kr_analytics_sites` | 2 | Yes | No | 1 | 1 | 1 |
| `kr_cannibal_cases` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_cannibal_history` | 0 | Yes | No | 1 | 1 | 1 |
| `kr_cannibal_urls` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_competitors` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_ga_rows` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_gsc_performance` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_gsc_properties` | 1 | Yes | No | 1 | 2 | 1 |
| `kr_keyword_list_items` | 2 | Yes | No | 1 | 2 | 2 |
| `kr_keyword_lists` | 3 | Yes | No | 1 | 1 | 1 |
| `kr_map_grid_points` | 100 | Yes | No | 1 | 2 | 1 |
| `kr_map_projects` | 4 | Yes | No | 1 | 1 | 1 |
| `kr_map_results` | 175 | Yes | No | 1 | 2 | 2 |
| `kr_metric_history` | 0 | Yes | No | 1 | 2 | 1 |
| `kr_personal_kd` | 3 | Yes | No | 1 | 1 | 1 |
| `kr_rank_projects` | 2 | Yes | No | 1 | 2 | 1 |
| `kr_rankings` | 3 | Yes | No | 1 | 3 | 2 |
| `kr_strategies` | 1 | Yes | No | 1 | 1 | 1 |
| `kr_strategy_clusters` | 2 | Yes | No | 1 | 1 | 2 |
| `kr_strategy_items` | 1 | Yes | No | 1 | 2 | 2 |
| `kr_tracked_keywords` | 2 | Yes | No | 1 | 3 | 2 |

### RLS policy details and grants

- **`ke_*` tables (9):** RLS enabled, **zero policies**, but data API grants exist for **`anon`**, **`authenticated`**, and **`service_role`** with full privileges (`DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE, UPDATE`). No repository SQL migration creates these `ke_*` RLS/policy settings; the live state is schema drift relative to repository migrations. Finding `MED-01`.
- **`kr_*` tables (26):** RLS enabled; grants are present for `authenticated` and `service_role` (no `anon` grants) with the same full privilege set. Policies are 25 owner-scoped `ALL` policies using `auth.uid()` and one `SELECT`-only policy `kr_metric_history_read` with `qual=true` for `authenticated`. The latter permits any authenticated user to read all metric-history rows; this is broad and should be reviewed against intended global-vs-tenant semantics (`MED-01`).
- None of the 35 Module 01 tables has forced RLS. Table owner is `postgres`; backend direct SQL runs with owner privileges that bypass RLS, so live RLS is the sole protection for data API access paths.
- Shared/crawler tables observed (not modified): `crawl_history`, `crawl_queue`, `domains`, `links`, `pages`, `projects`, `urls`, `users`, `websites`, `workspaces` — all have RLS enabled; only `workspaces` has 4 policies (`SELECT`, `INSERT`, `UPDATE`, `DELETE` for `authenticated`). Row counts: `domains=1`, `urls=1`, `pages=0`, `links=0`, `projects=2`, `users=4`, `workspaces=2`, `websites=1`, `crawl_queue=1`, `crawl_history=1`.

### Unique constraints (17)

`ke_cluster_assignments (cluster_id, keyword_id)`, `ke_cluster_assignments (keyword_id)`, `ke_clusters (cluster_key, market)`, `ke_keyword_metrics (keyword_id)`, `ke_keyword_sources (keyword_id, page_id, source_field)`, `ke_keyword_suggestions (normalized_seed, suggested_keyword_id, market)`, `ke_keywords (normalized_keyword, market, language)`, `ke_parent_topics (cluster_id)`, `ke_search_intents (keyword_id)`, `kr_cannibal_cases (user_id, domain, normalized_keyword)`, `kr_cannibal_urls (case_id, url)`, `kr_competitors (project_id, domain)`, `kr_gsc_properties (user_id, property_url)`, `kr_keyword_list_items (list_id, keyword_id)`, `kr_map_grid_points (project_id, row_index, col_index)`, `kr_strategy_items (cluster_id, keyword_id)`, `kr_tracked_keywords (project_id, normalized_keyword)`.

### Foreign-key inventory (45)

`ke_cluster_assignments.cluster_id` -> `ke_clusters.id` (CASCADE); `ke_cluster_assignments.keyword_id` -> `ke_keywords.id` (CASCADE); `ke_keyword_metrics.keyword_id` -> `ke_keywords.id` (CASCADE); `ke_keyword_sources.domain_id` -> `domains.id` (SET NULL); `ke_keyword_sources.keyword_id` -> `ke_keywords.id` (CASCADE); `ke_keyword_sources.page_id` -> `pages.id` (SET NULL); `ke_keyword_sources.url_id` -> `urls.id` (SET NULL); `ke_keyword_suggestions.suggested_keyword_id` -> `ke_keywords.id` (CASCADE); `ke_parent_topics.cluster_id` -> `ke_clusters.id` (CASCADE); `ke_search_intents.keyword_id` -> `ke_keywords.id` (CASCADE); `kr_ai_mentions.project_id` -> `kr_rank_projects.id` (CASCADE); `kr_ai_mentions.user_id` -> `users.id` (SET NULL); `kr_alert_events.alert_id` -> `kr_alerts.id` (CASCADE); `kr_alert_events.project_id` -> `kr_rank_projects.id` (CASCADE); `kr_alerts.project_id` -> `kr_rank_projects.id` (CASCADE); `kr_alerts.tracked_keyword_id` -> `kr_tracked_keywords.id` (CASCADE); `kr_analytics_events.site_id` -> `kr_analytics_sites.id` (CASCADE); `kr_analytics_funnels.site_id` -> `kr_analytics_sites.id` (CASCADE); `kr_analytics_sites.user_id` -> `users.id` (CASCADE); `kr_cannibal_cases.user_id` -> `users.id` (SET NULL); `kr_cannibal_history.case_id` -> `kr_cannibal_cases.id` (CASCADE); `kr_cannibal_urls.case_id` -> `kr_cannibal_cases.id` (CASCADE); `kr_competitors.project_id` -> `kr_rank_projects.id` (CASCADE); `kr_ga_rows.site_id` -> `kr_analytics_sites.id` (CASCADE); `kr_gsc_performance.property_id` -> `kr_gsc_properties.id` (CASCADE); `kr_gsc_properties.user_id` -> `users.id` (CASCADE); `kr_keyword_list_items.keyword_id` -> `ke_keywords.id` (CASCADE); `kr_keyword_list_items.list_id` -> `kr_keyword_lists.id` (CASCADE); `kr_keyword_lists.user_id` -> `users.id` (CASCADE); `kr_map_grid_points.project_id` -> `kr_map_projects.id` (CASCADE); `kr_map_projects.user_id` -> `users.id` (CASCADE); `kr_map_results.grid_point_id` -> `kr_map_grid_points.id` (CASCADE); `kr_map_results.project_id` -> `kr_map_projects.id` (CASCADE); `kr_metric_history.keyword_id` -> `ke_keywords.id` (CASCADE); `kr_personal_kd.user_id` -> `users.id` (SET NULL); `kr_rank_projects.user_id` -> `users.id` (CASCADE); `kr_rankings.project_id` -> `kr_rank_projects.id` (CASCADE); `kr_rankings.tracked_keyword_id` -> `kr_tracked_keywords.id` (CASCADE); `kr_strategies.user_id` -> `users.id` (CASCADE); `kr_strategy_clusters.pillar_keyword_id` -> `ke_keywords.id` (SET NULL); `kr_strategy_clusters.strategy_id` -> `kr_strategies.id` (CASCADE); `kr_strategy_items.cluster_id` -> `kr_strategy_clusters.id` (CASCADE); `kr_strategy_items.keyword_id` -> `ke_keywords.id` (CASCADE); `kr_tracked_keywords.keyword_id` -> `ke_keywords.id` (SET NULL); `kr_tracked_keywords.project_id` -> `kr_rank_projects.id` (CASCADE).

### Index inventory (72)

- `ke_analysis_history` (2): `idx_ke_analysis_history_action`, `ke_analysis_history_pkey`
- `ke_cluster_assignments` (4): `idx_ke_cluster_assignments_cluster`, `ke_cluster_assignments_cluster_id_keyword_id_key`, `ke_cluster_assignments_keyword_id_key`, `ke_cluster_assignments_pkey`
- `ke_clusters` (3): `idx_ke_clusters_market`, `ke_clusters_cluster_key_market_key`, `ke_clusters_pkey`
- `ke_keyword_metrics` (2): `ke_keyword_metrics_keyword_id_key`, `ke_keyword_metrics_pkey`
- `ke_keyword_sources` (5): `idx_ke_keyword_sources_domain`, `idx_ke_keyword_sources_keyword`, `idx_ke_keyword_sources_page`, `ke_keyword_sources_keyword_id_page_id_source_field_key`, `ke_keyword_sources_pkey`
- `ke_keyword_suggestions` (3): `idx_ke_suggestions_seed`, `ke_keyword_suggestions_normalized_seed_suggested_keyword_id_key`, `ke_keyword_suggestions_pkey`
- `ke_keywords` (5): `idx_ke_keywords_market`, `idx_ke_keywords_normalized`, `idx_ke_keywords_source`, `ke_keywords_normalized_keyword_market_language_key`, `ke_keywords_pkey`
- `ke_parent_topics` (2): `ke_parent_topics_cluster_id_key`, `ke_parent_topics_pkey`
- `ke_search_intents` (3): `idx_ke_search_intents_intent`, `ke_search_intents_keyword_id_key`, `ke_search_intents_pkey`
- `kr_ai_mentions` (1): `kr_ai_mentions_pkey`
- `kr_alert_events` (1): `kr_alert_events_pkey`
- `kr_alerts` (1): `kr_alerts_pkey`
- `kr_analytics_events` (2): `idx_kr_analytics_events_site_time`, `kr_analytics_events_pkey`
- `kr_analytics_funnels` (1): `kr_analytics_funnels_pkey`
- `kr_analytics_sites` (1): `kr_analytics_sites_pkey`
- `kr_cannibal_cases` (2): `kr_cannibal_cases_pkey`, `kr_cannibal_cases_user_domain_keyword_key`
- `kr_cannibal_history` (1): `kr_cannibal_history_pkey`
- `kr_cannibal_urls` (2): `kr_cannibal_urls_case_id_url_key`, `kr_cannibal_urls_pkey`
- `kr_competitors` (2): `kr_competitors_pkey`, `kr_competitors_project_id_domain_key`
- `kr_ga_rows` (2): `idx_kr_ga_rows_site_date`, `kr_ga_rows_pkey`
- `kr_gsc_performance` (2): `idx_kr_gsc_performance_property_date`, `kr_gsc_performance_pkey`
- `kr_gsc_properties` (2): `kr_gsc_properties_pkey`, `kr_gsc_properties_user_id_property_url_key`
- `kr_keyword_list_items` (2): `kr_keyword_list_items_list_id_keyword_id_key`, `kr_keyword_list_items_pkey`
- `kr_keyword_lists` (1): `kr_keyword_lists_pkey`
- `kr_map_grid_points` (2): `kr_map_grid_points_pkey`, `kr_map_grid_points_project_id_row_index_col_index_key`
- `kr_map_projects` (1): `kr_map_projects_pkey`
- `kr_map_results` (2): `idx_kr_map_results_project`, `kr_map_results_pkey`
- `kr_metric_history` (2): `idx_kr_metric_history_keyword`, `kr_metric_history_pkey`
- `kr_personal_kd` (1): `kr_personal_kd_pkey`
- `kr_rank_projects` (2): `idx_kr_rank_projects_user`, `kr_rank_projects_pkey`
- `kr_rankings` (3): `idx_kr_rankings_keyword`, `idx_kr_rankings_project_checked`, `kr_rankings_pkey`
- `kr_strategies` (1): `kr_strategies_pkey`
- `kr_strategy_clusters` (1): `kr_strategy_clusters_pkey`
- `kr_strategy_items` (2): `kr_strategy_items_cluster_id_keyword_id_key`, `kr_strategy_items_pkey`
- `kr_tracked_keywords` (3): `idx_kr_tracked_keywords_project`, `kr_tracked_keywords_pkey`, `kr_tracked_keywords_project_id_normalized_keyword_key`

### Data-integrity checks and hygiene observations

- `kr_rankings.checked_at`: 3 rows, 3 non-null.
- `ke_keywords.normalized_keyword`: 4 rows, 4 non-null; no duplicate normalized keywords detected.
- `kr_gsc_properties.property_url`: 1 row, non-null.
- `kr_analytics_sites.domain`: 2 rows, 2 non-null.
- `kr_map_projects.user_id`: 4 rows, 4 non-null.
- No same-timestamp duplicate rankings detected in live data; no FK orphans detected.
- Live data contains residual verification/demo rows: `verify-module01.example` domain/project artifacts, multiple map projects (4 projects / 100 grid points / 175 results, all results `unavailable`), 3 unavailable rankings across 2 rank projects, 3 analytics events across 2 sites, 3 personal KD rows, 3 keyword lists with 2 items, 1 strategy with 2 clusters and 1 item, 4 keywords with `search_volume`/`cpc` null and difficulty 0 (`internal_kd_v1`), 1 GSC property (example.com, disconnected), 1 alert with `last_side` null and 0 alert events. This is an informational data-hygiene finding, not a schema-integrity failure.
- Live crawler data has `pages=0` and `links=0`, so live Keyword Explorer discovery suggestions and Cannibalization have no indexed page corpus. Both features correctly return no-crawler-data states rather than starting crawls.

---

## F. API and Functional Verification

### Endpoint inventory (68 operations)

Auth column: **No** means no bearer-token dependency observed in route code; **Yes** means `Depends(require_user)`. “Verified” indicates the operation was exercised via probe/browser/tests and/or source/test inspection as noted.

#### Platform, session, and health (7)

| Method | Path | Auth | Audit result |
|---|---|---|---|
| POST | `/api/module-01/session` | No | **FAILED (CRIT-01)** — arbitrary email returns reusable JWT. |
| GET | `/api/module-01/integrations` | No | Verified — all five providers disconnected. |
| GET | `/api/v1/keywords-explorer/health` | No | Verified — registered health endpoint. |
| GET | `/api/v1/rank-tracker/health` | No | Verified — registered health endpoint. |
| GET | `/api/v1/gsc-insights/health` | No | Verified — registered health endpoint. |
| GET | `/api/v1/web-analytics/health` | No | Verified — registered health endpoint. |
| GET | `/api/v1/local-seo/health` | No | Verified — registered health endpoint. |

#### Keywords Explorer (13)

All 13 operations lack authentication (`HIGH-01`).

| Method | Path | Auth | Audit result |
|---|---|---|---|
| POST | `/api/module-01/keywords` | No | Verified create returned 200 without token. |
| GET | `/api/module-01/keywords` | No | Verified list returned 200 without token; `min_difficulty=101` and `limit=0` correctly 422. |
| GET | `/api/module-01/keywords/health` | No | Verified health. |
| POST | `/api/module-01/keywords/discover/domain` | No | Verified `no_crawler_data` response without token. |
| POST | `/api/module-01/keywords/discover/seed` | No | Verified `no_crawler_data` response without token. |
| POST | `/api/module-01/keywords/clustering/run` | No | Verified 200 empty clusters without token. |
| GET | `/api/module-01/keywords/clusters` | No | Covered by Keywords Explorer tests; no auth dependency. |
| GET | `/api/module-01/keywords/topics` | No | Covered by Keywords Explorer tests; no auth dependency. |
| GET | `/api/module-01/keywords/{keyword_id}` | No | Covered by Keywords Explorer tests; no auth dependency. |
| DELETE | `/api/module-01/keywords/{keyword_id}` | No | Verified unauthenticated deletion returned 200 (`deleted`, cascade flag). |
| GET | `/api/module-01/keywords/{keyword_id}/related` | No | Verified via browser overview related output and tests. |
| GET | `/api/module-01/keywords/{keyword_id}/difficulty` | No | Covered by Keywords Explorer tests; no auth dependency. |
| GET | `/api/module-01/keywords/{keyword_id}/overview` | No | Verified in browser E2E; no auth dependency. |

#### Rank Tracker (10)

| Method | Path | Auth | Audit result |
|---|---|---|---|
| GET | `/api/module-01/rank-tracker/projects` | Yes | Verified via tests/browser. |
| POST | `/api/module-01/rank-tracker/projects` | Yes | Verified via tests/browser. |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/alerts` | Yes | Verified via browser/tests; bad tracked keyword now 404 (`MED-08` fixed). |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/alerts` | Yes | Verified browser 1 alert / 0 crossing events; tie fix validated. |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/check` | Yes | Verified browser; stores unavailable with explicit disconnected-source message. |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/competitors` | Yes | Verified browser; competitor coverage 0% / visibility 0. |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/keywords` | Yes | Verified browser/tests; other-user access 403. |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/keywords` | Yes | Verified browser/tests. |
| POST | `/api/module-01/rank-tracker/projects/{project_id}/rankings/import` | Yes | Verified; negative/non-numeric positions now 400 (`MED-03` fixed). |
| GET | `/api/module-01/rank-tracker/projects/{project_id}/reports` | Yes | Verified tests/probe; other-user 403; no longer 500 after rejected invalid import. |

#### GSC Insights (6)

| Method | Path | Auth | Audit result |
|---|---|---|---|
| GET | `/api/module-01/gsc/status` | Yes | Verified browser — disconnected credentials message. |
| POST | `/api/module-01/gsc/properties` | Yes | Verified browser; empty URL now 400 (`MED-09` fixed). |
| POST | `/api/module-01/gsc/ctr` | No | Verified formula/zero-denominator; negative clicks/impressions now 422 (`MED-09` fixed). |
| POST | `/api/module-01/gsc/analyze` | Yes | Covered by GSC tests and service review. |
| POST | `/api/module-01/gsc/properties/{property_id}/import` | Yes | Covered by tests/service review; supplied-row import path. |
| GET | `/api/module-01/gsc/properties/{property_id}/reports` | Yes | Verified browser; other-user 404. |

#### Web Analytics (6)

| Method | Path | Auth | Audit result |
|---|---|---|---|
| GET | `/api/module-01/analytics/sites` | Yes | Covered by tests/source review. |
| POST | `/api/module-01/analytics/sites` | Yes | Verified browser — site created; unauthenticated creation denied. |
| POST | `/api/module-01/analytics/sites/{site_id}/collect` | No | **FAILED (HIGH-02)** — unauthenticated event write returned 200 for existing site. |
| GET | `/api/module-01/analytics/sites/{site_id}/dashboard` | Yes | Verified browser metrics and probe ordered dashboard. |
| POST | `/api/module-01/analytics/sites/{site_id}/funnels` | Yes | Verified ordered funnel probe and browser funnel display. |
| POST | `/api/module-01/analytics/sites/{site_id}/ga-import` | Yes | Verified browser/GA status disconnected; supplied-import tests. |

#### Personal KD, Cannibalization, Map Rank, Strategy/Lists, AI Visibility, Magic Tool (26)

| Method | Path | Auth | Audit result |
|---|---|---|---|
| POST | `/api/module-01/personal-kd` | Yes | Verified probe/browser; distinct calculation and recommendation field present. |
| GET | `/api/module-01/cannibalization` | Yes | Covered by tests/source review. |
| POST | `/api/module-01/cannibalization/run` | Yes | Verified browser no-crawler-data state; detection tests. |
| PATCH | `/api/module-01/cannibalization/{case_id}` | Yes | Covered by tests; browser review action untestable because live/test DB had no cases. |
| GET | `/api/module-01/map-rank/projects` | Yes | Verified tests/browser. |
| POST | `/api/module-01/map-rank/projects` | Yes | Verified browser; lat/lon/grid validation fixed (422/400, `MED-09`). |
| GET | `/api/module-01/map-rank/projects/{project_id}` | Yes | Verified browser/tests; other-user not found. |
| GET | `/api/module-01/map-rank/projects/{project_id}/compare` | Yes | Verified browser “Compared 25 cells”. |
| POST | `/api/module-01/map-rank/projects/{project_id}/import` | Yes | Verified tests/date-filter probe; backfill masking bug remains (`LOW-03`). |
| GET | `/api/module-01/lists` | Yes | Verified browser/tests. |
| POST | `/api/module-01/lists` | Yes | Verified browser/tests; blank name rejected. |
| PATCH | `/api/module-01/lists/{list_id}` | Yes | Verified browser rename; blank name now 400; other-user 404. |
| GET | `/api/module-01/lists/{list_id}` | Yes | Verified browser; other-user 404. |
| GET | `/api/module-01/lists/{list_id}/export` | Yes | Verified browser CSV download with expected filename/header. |
| POST | `/api/module-01/lists/{list_id}/items` | Yes | Verified browser; nonexistent keyword now 404. |
| POST | `/api/module-01/lists/{list_id}/items/move` | Yes | Verified browser cross-list move; missing target list now 404 (was 500). |
| DELETE | `/api/module-01/lists/{list_id}/items/{keyword_id}` | Yes | Verified browser remove; other/missing list now 404 (was 500). |
| GET | `/api/module-01/strategies` | Yes | Verified browser/tests. |
| POST | `/api/module-01/strategies` | Yes | Verified browser; blank name now 400. |
| GET | `/api/module-01/strategies/{strategy_id}` | Yes | Verified browser; other-user 404. |
| POST | `/api/module-01/strategies/{strategy_id}/clusters` | Yes | Verified browser; non-owned/missing strategy now 404 (was 500); blank name now 400; bad pillar keyword 404. |
| POST | `/api/module-01/strategies/clusters/{cluster_id}/items` | Yes | Verified browser; other cluster 404; bad keyword 404. |
| POST | `/api/module-01/strategies/items/move` | Yes | Verified browser valid move; cross-strategy now 400; duplicate target now 409. |
| GET | `/api/module-01/ai-visibility` | Yes | Verified browser unavailable status/disclaimer. |
| POST | `/api/module-01/ai-visibility/import` | Yes | Covered by tests/service review; supplied mentions only. |
| GET | `/api/module-01/magic-tool` | No | Verified probe empty result/filter metadata; no auth dependency. |

### Functional verification highlights

- **Keywords Explorer:** CRUD, filters, domain/seed discovery, clustering, overview/related data all operate; filter bounds return 422; no indexed crawler data yields explicit no-crawler banners, not invented suggestions. Security failure: all 13 module routes are unauthenticated.
- **Rank Tracker:** Full create project → add keyword → add competitor → check rankings → alerts workflow works. Live source unavailable stores `pending`/`unavailable` rows and a clear message. Import validation rejects invalid positions; report ownership returns 403; alert threshold crossing works deterministically after tie-break fix.
- **GSC Insights:** Disconnected-state handling, property save, report load, hidden-query note, top-query empty state, CTR formula, and zero-impression behavior verified. Negative clicks/impressions now return 422. No live GSC fetch exists.
- **Web Analytics:** Site creation and first-party event ingestion/dashboard/funnel work; dashboard metrics observed in browser: page views 1, unique visitors 1, sessions 3, conversions 1, outbound clicks 1; funnel display `Signup: /=1 → /pricing=0 → /signup=0` for that browser flow; ordered three-step probe produced 1/1/1. GA import state is disconnected and explicit. Security failure: unauthenticated collection for any existing site ID.
- **Lists and Strategy:** Browser verified create list with keyword, rename, client search filter hide/show, CSV export (`Renamed list.csv`, header `keyword,normalized_keyword,market,language,difficulty,intent`), move across lists, remove; create strategy with 2 clusters, add keyword to Pillar topic, move to Supporting topics. Post-fix validation returns 404/400/409 instead of 500/corruption where audited.

---

## G. Calculation and Algorithm Verification

| Area | Method / formula observed | Verification result | Status |
|---|---|---|---|
| General KD and intent | Internal heuristic `internal_kd_v1`; rule-based intent `rule_based_v1`; disclaimers that values are internal estimates, not Ahrefs/Google data. Live rows show difficulty 0 with `internal_kd_v1`. | Source review, tests, live DB inspection. No external ground-truth validation is available. | **PARTIALLY VERIFIED** |
| Personal KD (SE-M01) | Distinct weighted ease formula over topical/content/title-heading/internal-linking/backlink/ranking factors; `method=personal_kd_v1`; unavailable signals listed rather than fabricated; recommendation string always returned. | Probe on no-data domain returned General KD 0, Personal KD 0, missing signals list, recommendation `"No indexed pages were found for this domain, so personalization is limited."`; seeded-domain test passes and distinguishes domains. Bug: substring domain/keyword checks (`MED-10`). | **PARTIALLY VERIFIED** |
| Keyword suggestions and relevance | Relevance = `0.30*overlap + 0.20*text_similarity + 0.25*page_overlap + 0.15*tf_score + 0.10*contains_seed`, scaled to 100. | Logic reviewed; no-crawler-data path verified. Bug: `max_frequency` computed from deduplicated keyword keys while term frequency uses occurrence count, so TF component is mis-scaled (`LOW-01`). | **PARTIALLY VERIFIED** |
| Clustering / parent topics | `token_similarity_cooccurrence_v1`; returns empty clusters without crawler data. | Probe returned 0 clusters and no fabricated keywords; tests present for clustering. | **PARTIALLY VERIFIED** |
| Ranking alert crossing | Latest position evaluation with previous-side crossing threshold; deterministic ordering after fix (`checked_at`, `created_at`, stable insertion/Ascending-created/id tie-break). | `test_alert_threshold_crossing_notifies_once` failed during baseline due timestamp ties; after fix passed 6/6 repeated runs and full suite. Browser import flow produced 1 alert, 0 events as expected. | **VERIFIED** |
| GSC CTR and hidden-query gap | `CTR = (Clicks / Impressions) * 100`; zero impressions yields `ctr=null`, `ctr_status=unavailable`, `reason=impressions_must_be_positive`; hidden-query gap compares supplied totals against visible query sums. | Probe: 5/100 → 5.0; 0/0 → unavailable with reason; negative clicks/impressions now 422. Browser: 20/1000 → 2%. Tests cover hidden queries. | **VERIFIED** |
| Web Analytics metrics and funnels | First-party event aggregation: page views, visitors, sessions, traffic sources, devices, custom events, outbound clicks, conversions; ordered funnel steps. | Browser metrics and funnel flow verified; ordered funnel probe matched 1/1/1; tests cover dashboard and GA disconnected status. | **VERIFIED** (first-party); **BLOCKED / NOT IMPLEMENTED** for live GA |
| Cannibalization (SE-M02) | Extracts keywords from indexed domain pages; requires multiple competing URLs and additional evidence (shared keyword alone is insufficient); no-crawl-data status. | Seeded-detection tests pass; browser live-state returned `No indexed pages were found. Cannibalization analysis does not start a crawl.`; live DB `pages=0`. Bug: substring domain matching (`MED-10`). | **PARTIALLY VERIFIED** |
| Map Rank grid and comparison | Grid coordinates generated around center, exact center verified at `40.7128/-74.006`; unavailable baseline cells preserved; date comparison reports missing rankings as unavailable. | Browser 25 cells all `unavailable`, compare `Compared 25 cells. Missing rankings stay unavailable.`; dates probe returned correct ranks per imported date. Memory result ordering fixed; baseline backfill masking remains (`LOW-03`). Live maps blocked. | **PARTIALLY VERIFIED** |
| Lists export / Strategy | CSV header `keyword,normalized_keyword,market,language,difficulty,intent`; duplicate/strategy integrity enforced; fixed validation/cross-strategy/duplicate handling. | Full browser workflow and tests verified; post-fix invalid cases return expected 4xx. | **VERIFIED** |
| AI Visibility | Stores supplied mentions only when given; otherwise reports `unavailable` with disclaimer; no live AI provider. | Browser `Status: unavailable`, disclaimer and empty mentions state; import path tested. | **PARTIALLY VERIFIED / live NOT IMPLEMENTED** |

---

## H. Frontend Build and Real-Browser E2E Verification

### Production build

- Command: `npm run build` in `frontend/`.
- Result: success with Vite v7.3.8; 33 modules transformed; generated:
  - `frontend/dist/index.html` (667 bytes)
  - `frontend/dist/assets/index-DD97mPIf.js` (265,250 bytes / 265.25 kB)
  - `frontend/dist/assets/index-DFpXCDL-.css` (9,236 bytes / 9.24 kB)
- Build time observed: 860 ms. Only generated `frontend/dist` changed; no frontend source was edited during the audit.

### Real-browser setup

- Browser: Playwright Python launching installed system Chrome via `channel="chrome"` (bundled Playwright Chromium is absent; see test section).
- Backend: isolated `127.0.0.1:8010` memory-mode uvicorn with database/Supabase env blanked.
- Frontend: isolated `127.0.0.1:5180` Vite dev server using temporary proxy config to 8010.
- Result: **13/13 steps passed; 0 console errors, 0 page errors, 0 failed requests, 0 HTTP >= 400 responses.**
- Page title observed: `Overview: wordcount.com/ - Ahrefs` (static title; low UI polish finding `LOW-04`).
- Navigation observed: exactly 9 Module 01 nav buttons (Keywords Explorer, Rank Tracker, GSC Insights, Web Analytics, Personal Keyword Difficulty, Cannibalization Report, Map Rank Tracker, Keyword Strategy Builder, AI Search Visibility).
- Default login via session form succeeded as `jacky@example.com`; integrations banner displayed GSC/GA/SERP/Maps/AI disconnected.

### Page-by-page browser results (all 9 pages)

| Page | Steps / evidence | Status |
|---|---|---|
| Keywords Explorer | Domain discovery and seed discovery both showed explicit no-crawler-data banners; matching mode showed empty state; saved-keyword table rendered `browser keyword` and `move target keyword`; overview displayed related keyword, unavailable search-volume/CPC/click/traffic/SERP notice, `Volume trend: no historical observations`, `SERP: unavailable`. | **PASS** (functional; unauth API finding remains) |
| Rank Tracker | Created project, added keyword and competitor, ran check: row remained `pending`/`unavailable`; message `No authorized ranking source is connected. Positions were stored as unavailable.`; competitor coverage 0% / visibility 0; alerts 1 / crossing events 0. | **PASS WITH LIMITATIONS** (live source blocked) |
| GSC Insights | Disconnected banner with missing-credentials detail; CTR 2% for 20/1000 using `CTR = (Clicks / Impressions) × 100`; saved property and loaded report with hidden-query note; top queries empty. | **PASS WITH LIMITATIONS** (live GSC not implemented) |
| Web Analytics | Created site and recorded page_view/outbound_click/conversion events; dashboard metrics: page views 1, unique visitors 1, sessions 3, conversions 1, outbound clicks 1; funnel rendered `Signup: /=1 → /pricing=0 → /signup=0`; GA import state visible and disconnected. | **PASS** (functional; unauth collect finding remains) |
| Personal Keyword Difficulty | General KD 0, Personal KD 0, Topical relevance 0, Content relevance 0, Ranking strength unavailable, Backlink strength unavailable, Missing signals present, error list empty. Recommendation: API returns a non-empty `recommendation` string and UI renders `<p>{result.recommendation}</p>`; E2E’s literal search for the word “recommendation” was false because the sentence itself does not contain that literal word. Direct probe confirmed `"No indexed pages were found for this domain, so personalization is limited."`; no `has_recommendation` field exists by design. | **PASS** (recommendation confirmed separately) |
| Cannibalization Report | Showed `No indexed pages were found. Cannibalization analysis does not start a crawl.`; no cases loaded; no errors. Review actions could not be browser-tested because no live/indexed cases existed. | **PASS WITH LIMITATIONS** |
| Map Rank Tracker | Grid created with 25 cells, all showing `unavailable`; keyword summary present; compare dates produced `Compared 25 cells. Missing rankings stay unavailable.` | **PASS WITH LIMITATIONS** (live maps blocked) |
| Keyword Strategy Builder (lists + clusters) | Created list with keyword; renamed to `Renamed list`; search filter hid/shown item as expected; CSV export downloaded `Renamed list.csv` with expected header; created second list, moved keyword across lists, removed it; created strategy with 2 clusters, added keyword to Pillar topic and moved to Supporting topics; no errors. | **PASS** |
| AI Search Visibility | `Status: unavailable`; disclaimer present (includes “never combined” wording in disclaimer); empty mentions state; no errors. | **PASS WITH LIMITATIONS** (live AI not implemented) |

---

## I. Defect Register, Test Results, Remediation Status, and Final Verdict

### Test results

#### Collection breakdown (exact, 146 tests collected)

| Category / file | Tests |
|---|---:|
| Direct Module 01 unit/API/architecture files | **62** |
| `tests/test_module_01.py` | 17 |
| `tests/test_module_01_api.py` | 9 |
| `tests/test_module_01_filters.py` | 4 |
| `tests/test_module_01_verification.py` | 7 |
| `tests/test_keywords_explorer.py` | 16 |
| `tests/test_architecture.py` | 7 |
| `backend/modules/module_01_keyword_research/tests/test_submodules.py` | 2 |
| Crawler/shared test files | **74** |
| `tests/test_assets.py` | 2 |
| `tests/test_cancellation.py` | 2 |
| `tests/test_crawler_regressions.py` | 24 |
| `tests/test_data_reuse.py` | 4 |
| `tests/test_dns_pinning.py` | 5 |
| `tests/test_fetcher.py` | 4 |
| `tests/test_global_crawler.py` | 4 |
| `tests/test_parser.py` | 4 |
| `tests/test_renderer.py` | 5 |
| `tests/test_robots.py` | 4 |
| `tests/test_safety.py` | 5 |
| `tests/test_scheduler.py` | 2 |
| `tests/test_site_audit.py` | 3 |
| `tests/test_url_normalizer.py` | 6 |
| Placeholder skipped files | **4** |
| `tests/test_auth.py`, `tests/test_crawler.py`, `tests/test_database.py`, `tests/test_projects.py` | 1 each |
| Real PostgreSQL integration file (all skipped) | **6** |
| `tests/test_postgres_integration.py` | 6 |
| **Total** | **146** |

#### Runs and outcomes

| Run | Outcome | Notes |
|---|---|---|
| Baseline full run #1 (pre-fix) | **135 passed, 1 failed, 10 skipped** (14.03s) | Failure: `tests/test_renderer.py::test_playwright_executes_javascript_and_extracts_links` (missing bundled browser). |
| Baseline full runs #2/#3 (pre-fix) | **134 passed, 2 failed, 10 skipped** (13.3–13.7s) | Added intermittent failure `tests/test_module_01.py::test_alert_threshold_crossing_notifies_once` (`len(events)==0`) due ranking timestamp tie. |
| Targeted Module 01 suite (post-fix) | **62 passed** (2.57s) | Direct module files listed above. |
| Final full run (post-fix, after all source edits) | **135 passed, 1 failed, 10 skipped, 1 warning** (15.05s) | Single failure remains Playwright bundled-browser missing; alert test passes deterministically. |
| Final real-browser E2E (post-fix) | **13/13 steps, 0 console/page/HTTP/failed-request errors** | System Chrome channel on isolated 8010/5180 servers. |

#### Skip reasons (10)

- `tests/test_auth.py:5: auth tests are not implemented yet`
- `tests/test_crawler.py:5: crawler tests are not implemented yet`
- `tests/test_database.py:5: database tests are not implemented yet`
- `tests/test_projects.py:5: projects tests are not implemented yet`
- `tests/test_postgres_integration.py` (6 tests at lines 20, 26, 49, 81, 123, 135): `Configured database is not the application Supabase project` — test contract expects project ref `qglahvasgmsdxnaxiltc`; configured/live project is `fxoiduajfccumssiyfvg`.

#### Remaining failure (exact)

`tests/test_renderer.py::test_playwright_executes_javascript_and_extracts_links` fails with Playwright `BrowserType.launch` error because the executable at `C:\Users\devops-ops2\AppData\Local\ms-playwright\chromium_headless_shell-1260\chrome-headless-shell-win64\chrome-headless-shell.exe` does not exist. Installing Playwright browsers or changing test instrumentation is an environment/test setup action and was not performed during source remediation.

### Defect register

Statuses: **Fixed** = safe Module 01 source change applied and verified; **Open** = confirmed defect not remediated (proposed fix documented); **Blocked** = external dependency/environment limitation; **Informational** = observation.

| ID | Severity | Defect and reproduction / evidence | Status |
|---|---|---|---|
| CRIT-01 | Critical | `POST /api/module-01/session` with arbitrary email returns valid JWT with no credential check. Reproduced: `victim@example.com` and `VICTIM@example.com` both returned 200, same user ID, and token accessed protected `/rank-tracker/projects` with 200. | **Open** |
| HIGH-01 | High | All 13 `/api/module-01/keywords*` routes lack `require_user`. Unauthenticated create/list/delete/discovery/clustering/magic-tool calls returned 200; deletion reported cascade behavior. | **Open** |
| HIGH-02 | High | `POST /api/module-01/analytics/sites/{site_id}/collect` writes events for any existing site UUID with no auth/site key. Reproduced 200 without token. | **Open** |
| MED-01 | Medium | Live Supabase schema drift: all 9 `ke_*` tables RLS-enabled with 0 policies but full `anon`/`authenticated`/`service_role` grants; no repo SQL migration defines those settings. `kr_metric_history` SELECT policy is `USING (true)` for any authenticated user. 26 `kr_*` policies otherwise owner-scoped on `auth.uid()`. | **Open** |
| MED-02 | Medium | Ranking latest-position ordering non-deterministic on equal timestamps. Baseline full runs #2/#3 failed `test_alert_threshold_crossing_notifies_once` with 0 events. Memory ordering now uses `checked_at/created_at/insertion`; PostgreSQL uses `checked_at DESC NULLS LAST, created_at DESC NULLS LAST, id DESC`; targeted test passes 6/6 repeats. | **Fixed** |
| MED-03 | Medium | Ranking import accepted `position: -5` and `position: "abc"` as `ranked`, then `/reports` returned 500 `TypeError` comparing string/int. Now returns 400 `Ranking position must be a positive integer or null`; reports no longer breaks. | **Fixed** |
| MED-04 | Medium | Keyword Strategy routes raised uncaught `Module01Error` 500s: DELETE list item on other/missing list, move-list target missing, POST cluster on other/missing strategy. Post-fix probe returns 404 `List not found` / `Strategy not found`; handlers catch `Module01Error`/`ModuleRepositoryError`. | **Fixed** |
| MED-05 | Medium | List item accepted nonexistent `keyword_id` (200 in memory; orphan hidden in detail). Post-fix returns 404 `Keyword not found`. | **Fixed** |
| MED-06 | Medium | Strategy cluster accepted nonexistent `pillar_keyword_id`; list rename accepted blank `"   "`; strategy create accepted empty name; cluster create accepted blank name. Post-fix: bad pillar 404 `Keyword not found`; blank rename 400 `List name is required`; blank strategy 400 `Strategy name is required`; blank cluster 400 `Cluster name is required`. | **Fixed** |
| MED-07 | Medium | Strategy item move allowed cross-strategy moves and duplicate target cluster moves in memory (200; Postgres unique constraint risk). Post-fix: cross-strategy 400 `Cannot move items across strategies`; duplicate in same strategy 409 `Keyword already exists in target cluster`; valid move still 200. | **Fixed** |
| MED-08 | Medium | Rank alert accepted nonexistent `tracked_keyword_id` (200 in memory; FK would fail in Postgres). Post-fix returns 404 `Tracked keyword not found`. | **Fixed** |
| MED-09 | Medium | Map project accepted out-of-range latitude `999` and only service validated parity; GSC property accepted empty `property_url`; GSC CTR accepted negative clicks returning `ctr:-5.0`. Post-fix: latitude/longitude Pydantic bounds 422; `grid_size` schema bounded 3–15 and service parity check remains 400; empty property URL 400; negative clicks/impressions 422 while zero impressions still returns 200 `unavailable`. | **Fixed** |
| MED-10 | Medium | Domain/keyword substring false positives: Personal KD filters pages with `hostname.endswith(domain)`/`domain in hostname` and checks keyword substrings in title/headings/body (e.g. `car` can match `career`); Cannibalization filters with `domain in hostname/url`. Should use boundary-safe `domain_matches`/token-boundary matching. | **Open** |
| LOW-01 | Low | Suggestion relevance computes `max_frequency` from deduplicated candidate key count (always 1) while term frequency uses occurrence count, inflating TF/saturating score. Compute max occurrence across candidates. | **Open** |
| LOW-02 | Low | Memory `list_map_results` returned insertion order while Postgres orders `tracked_at DESC`. Memory now sorts `tracked_at DESC` with stable insertion tie-break. | **Fixed** |
| LOW-03 | Low | Map creation stores an unavailable baseline result at current time for every cell; in the untargeted latest view, this baseline (newer timestamp) can mask older backfilled imported ranked rows (e.g. Jan/Feb 2026 imports), though explicit `tracked_on` date filters return imported rows. Consider excluding baseline placeholder from latest precedence or distinguishing baseline source. | **Open** |
| LOW-04 | Low | Frontend `<title>` is static `Overview: wordcount.com/ - Ahrefs` regardless of selected Module 01 page/domain; cosmetic/navigation polish only. | **Open** |
| TEST-01 | Medium | Full pytest not green: 1 failed (Playwright browser executable missing), 10 skipped (4 placeholder test files, 6 Postgres integration tests skipped because test expects project ref `qglahvasgmsdxnaxiltc` vs configured `fxoiduajfccumssiyfvg`). Previous status report claim of 136 passed / 0 failed / live Chromium is contradicted by audit evidence. | **Open / Blocked (environment/test config)** |
| DATA-01 | Informational | Live database contains residual verification/demo rows (duplicate map projects/results, unavailable rankings, analytics events, personal KD rows, keyword lists/strategies, verify domain/project, example.com disconnected GSC property) and no crawled pages. Cleanup/reseed decision is operational, not a schema fault. | **Informational** |

### Source changes applied during audit (safe Module 01 fixes only)

No database migration, no crawler file, no shared file, no API path, and no frontend source file was changed. Generated `frontend/dist` was rebuilt for verification. Applied source edits:

1. `backend/modules/module_01_keyword_research/shared_services/repository.py`
   - Deterministic memory ranking ordering on timestamp ties.
   - PostgreSQL ranking order adds `created_at DESC NULLS LAST, id DESC` tie-break.
   - Memory map-result ordering aligned to PostgreSQL `tracked_at DESC`.
2. `backend/modules/module_01_keyword_research/shared_services/service.py`
   - Ranking import validation for non-object rows, non-numeric/boolean/fractional/non-positive positions; all invalid rows rejected before storage so later reports cannot break.
   - Alert creation validates `tracked_keyword_id` belongs to project.
   - Strategy creation trims name and rejects blank names.
3. `backend/modules/module_01_keyword_research/keyword_strategy/routes.py`
   - Error handling for delete list item, move list item, create strategy, add strategy cluster.
   - Blank list rename/strategy/cluster validation; nonexistent keyword validation for list item and cluster pillar; cluster name trimming.
   - Cross-strategy move rejection and duplicate target-cluster 409 check.
4. `backend/modules/module_01_keyword_research/gsc_insights/api.py`
   - Reject empty/whitespace GSC `property_url` with 400; trims valid URL.
5. `backend/modules/module_01_keyword_research/gsc_insights/schemas.py`
   - `CtrRequest`: non-negative clicks and impressions via Pydantic `Field(ge=0)` (zero impressions still handled as unavailable by metrics function).
6. `backend/modules/module_01_keyword_research/map_rank_tracker/schemas.py`
   - Latitude `[-90, 90]`, longitude `[-180, 180]`, grid size `[3, 15]` boundaries (odd-grid validation remains in service, 400 for even values).

### Proposed remediation (not applied; requires design/migration coordination)

1. **Fix authentication immediately (`CRIT-01`).** Disable open email-to-JWT minting in production. Use verified Supabase Auth/password/OAuth session exchange, restrict any developer login to explicit non-production mode and preconfigured fixtures, and rotate `JWT_SECRET`/tokens if the current open session behavior was reachable in a deployed environment.
2. **Protect Keywords Explorer and global catalog writes (`HIGH-01`).** Add `require_user` to all 13 `module_router` operations, update frontend/tests accordingly, and restrict global keyword/catalog mutation/deletion to authenticated admin/service role or explicit user ownership. Preserve existing API paths. Add regression tests asserting 401/403 for every unauthenticated operation.
3. **Secure analytics collection (`HIGH-02`).** Introduce a per-site public write key (or signed token/origin allowlist plus rate limiting) separate from user JWT so first-party event beacons remain functional without allowing arbitrary writes to any known site UUID. Validate event payload sizes/types and return 401/403 for unauthorized collection.
4. **Create reviewed SQL migration for live drift (`MED-01`).** Revoke all privileges from `anon` on `ke_*`; replace broad grants with explicit least-privilege policies (e.g., service-role-only catalog writes, authenticated read only if intended); add owner policies for any user-facing `ke_*` access; narrow `kr_metric_history_read` away from `USING (true)` if keyword history is tenant-specific or document/partition it as intentionally global; commit migration files matching live schema and re-run RLS/grant tests.
5. **Fix matcher and scoring correctness (`MED-10`, `LOW-01`).** Reuse `domain_matches` and token-boundary checks in Personal KD and Cannibalization; compute suggestion TF normalization from the true maximum occurrence count across candidates. Add unit tests for `car` vs `career` and `example.com` vs `notexample.com`.
6. **Fix map baseline/backfill semantics (`LOW-03`).** Prefer explicit imports over creation-time placeholder rows when choosing latest representative, or omit placeholder results from history/latest selection while still rendering unavailable cells; add tests for importing data older than project creation.
7. **Repair test harness and CI gates (`TEST-01`).** Install Playwright browsers in CI (`playwright install`) or make renderer test skip explicitly with clear marker; align PostgreSQL integration test project-ref expectation with deployment configuration (or parameterize expected ref from env); replace placeholder tests with real auth/crawler/database/projects coverage; add security regression tests and browser smoke test.
8. **Frontend polish (`LOW-04`) and data hygiene (`DATA-01`).** Make document title reflect active page/domain; decide whether residual verification rows in the live project should be archived/cleaned with a reversible script.

### Final verdict: FAIL

Module 01 demonstrates substantial working functionality: all 9 frontend pages load and complete tested workflows, the Vite build succeeds, real-browser E2E passes 13/13 steps with zero errors, 62/62 direct Module 01 tests pass after remediation, database structural integrity is good (35 tables, 45 FKs, 17 unique constraints, 72 indexes, zero orphans), and all 16 protected crawler hashes are unchanged.

The **FAIL** verdict is driven by unresolved critical/high security failures (arbitrary-email JWT impersonation, unauthenticated destructive Keywords Explorer routes, unauthenticated analytics event injection), live database RLS/grant drift with zero-policy `ke_*` tables, remaining medium correctness bugs, and a non-green test suite with material skipped coverage. Re-audit should occur after authentication, endpoint authorization, database migration, matcher fixes, and test-environment remediation are implemented and verified.
