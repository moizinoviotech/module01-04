# Crawler Technical Documentation

**Project:** Ahrefs Clone (SEO analytics platform)  
**Subsystem documented:** The crawler system actually implemented in this repository — the shared crawl engine, the Global Web Crawler (`SEOPlatformBot`), the project Site Audit Crawler (`SEOPlatformSiteAudit`), its persistence layer, API routes, configuration, database schema, and tests.  
**Documentation date:** 2026-12-23  
**Source of truth:** Every statement below was checked against the files in `backend/`, `database/`, `tests/`, and `docs/` as they exist on disk. No application code, schema, environment variable, or configuration was modified to produce this document.

### Status labels used throughout

| Label | Meaning |
| --- | --- |
| **Implemented** | Behaviour exists in source code and is reachable or exercised. |
| **Partially implemented** | Some code exists, but wiring is incomplete, behaviour differs between storage backends, or only part of the intended capability is present. |
| **Placeholder** | Scaffold only: raises `NotImplementedError`, returns a stub health payload, or is an empty `TODO` SQL file. |
| **Recommended future improvement** | Not present in the code; proposed for future work. |
| **Not used** | Listed in `requirements.txt` or present in `database/`, but not referenced by the crawler code. |

### Honesty notes about this document

- The repository contains **no architecture decision records (ADRs), design notes, or commit history** explaining why technologies were originally chosen. Where this document explains "why selected", it derives the reason from how the code is actually written. It does **not** claim that an alternative was formally evaluated or rejected.
- Performance numbers, crawl throughput figures, or test counts are **not invented**. The only test numbers reported are from an actual pytest run recorded in Section 10.
- Secrets are **not reproduced**. `backend/.env` exists on disk; its values are intentionally not documented. Only variable names and defaults from `backend/config.py` and `backend/.env.example` are shown.
- The scaffolded `frontend/` directory was left untouched and is outside the scope of this crawler document; the repository README describes it as a React (Vite) UI.

### Table of contents

1. [Project Overview](#1-project-overview)
2. [Complete Folder and File Explanation](#2-complete-folder-and-file-explanation)
3. [Technology and Library Explanation](#3-technology-and-library-explanation)
4. [Alternative Technology Comparison](#4-alternative-technology-comparison)
5. [Step-by-Step Workflows](#5-step-by-step-workflows)
6. [Algorithms and Logic](#6-algorithms-and-logic)
7. [Database Architecture](#7-database-architecture)
8. [API Endpoints](#8-api-endpoints)
9. [Security and Reliability](#9-security-and-reliability)
10. [Testing and QA](#10-testing-and-qa)
11. [Mermaid Diagrams](#11-mermaid-diagrams)
12. [Future Improvements](#12-future-improvements)
13. [Final Summary](#13-final-summary)

---

## 1. Project Overview

### 1.1 What the repository contains

The repository is an Ahrefs-style SEO analytics platform scaffold. Most feature packages are placeholders, but one complete vertical slice has real implementation: **web crawling**.

There are two crawler products sharing one engine:

1. **Global Web Crawler — `SEOPlatformBot`**
   - Continuously crawls public web pages from seed URLs, discovers links (internal and external), sitemaps, and robots.txt rules.
   - Maintains a shared public crawl index in PostgreSQL (`domains`, `websites`, `urls`, `pages`, `links`, `crawl_queue`, `crawl_history`, `page_snapshots`, `robots_cache`).
   - Prioritizes seeds, homepages, shallow pages, frequently linked pages, and stale pages using a deterministic score (`compute_priority`).
   - Runs through `GlobalCrawler` and is controlled through `/api/crawler/global/*` routes.

2. **Site Audit Crawler — `SEOPlatformSiteAudit`**
   - Crawls one project's website (scope constrained to the starting host, optionally including subdomains).
   - Stores crawl metadata in `project_crawls`, per-URL rows in `project_crawl_urls`, and page-level audit payloads/issues in `audit_results`.
   - Supports configurable `max_urls`, `concurrency`, `urls_per_minute`, `max_depth`, `include_subdomains`, `render_js`, cancellation, and project-ownership checks.
   - Can reuse fresh page data already crawled by the global crawler because both share the same page/URL tables and `SharedCrawlEngine`.

The shared engine (`backend/shared/crawler/`) is the core of both products.

### 1.2 Architecture at a glance

```
FastAPI app (backend/main.py)
  ├── lifespan: validate_runtime_settings() -> init_store()
  ├── health routes (/health, /health/db)
  ├── crawler info pages (/crawler, /crawler/site-audit)
  ├── dev fixture route (/api/dev/fixtures/site-audit, only DEBUG + ENABLE_DEV_FIXTURES)
  ├── Global crawler routes (/api/crawler/global/*)
  │      └── GlobalCrawler (features/global_crawler/crawler.py)
  │             ├── features/global_crawler/indexer.py
  │             ├── features/global_crawler/priority.py
  │             └── SharedCrawlEngine (shared/crawler/crawl_manager.py)
  └── Site Audit routes (/api/crawler/audit/*, /api/v1/site-audit/health)
         └── SiteAuditCrawler (features/site_audit/crawler.py)
                ├── features/site_audit/audit_results.py
                └── SharedCrawlEngine (same engine, different CrawlPolicy)

SharedCrawlEngine collaborators:
  ├── CrawlStore (MemoryStore or PostgresStore)      -> store.py
  ├── HttpFetcher (httpx + SafeTransport + pinning)   -> fetcher.py, pinned_transport.py, safety.py
  ├── RobotsClient / RobotsCache                      -> robots.py
  ├── DomainScheduler                                 -> scheduler.py
  ├── PageRenderer / FakeRenderer (optional Playwright)-> renderer.py
  ├── parser (BeautifulSoup + lxml)                   -> parser.py
  ├── URL discovery (links, robots sitemaps, XML)     -> url_discovery.py
  ├── URL normalization                               -> url_normalizer.py
  ├── data reuse / content hashing                    -> data_reuse.py
  └── AssetCache (in-memory)                          -> assets.py
```

### 1.3 What is implemented versus what is not

| Capability | Status | Evidence |
| --- | --- | --- |
| Shared crawl engine (fetch → robots → scope → reuse → parse → discover → persist) | Implemented | `shared/crawler/crawl_manager.py` |
| Global crawler queue, priority, indexing, recrawl | Implemented | `features/global_crawler/crawler.py`, `indexer.py`, `priority.py` |
| Site Audit crawler with workers, cancellation, issue reporting | Implemented | `features/site_audit/crawler.py`, `audit_results.py` |
| HTTP fetching with redirects, retries, timeouts, byte limits, content-type limits | Implemented | `shared/crawler/fetcher.py` |
| SSRF protection with DNS resolution checks and IP-pinned transport | Implemented | `shared/crawler/safety.py`, `pinned_transport.py` |
| robots.txt parser, allow/disallow rules, crawl-delay, fetch fallback states | Implemented (custom parser, in-memory cache) | `shared/crawler/robots.py` |
| Sitemap and robots sitemap discovery | Implemented (XML + gzip, sitemapindex) | `shared/crawler/url_discovery.py` |
| Optional JavaScript rendering with Playwright | Implemented, requires browser binaries; not installed in this environment | `shared/crawler/renderer.py` |
| Static asset caching with Cache-Control / ETag / Last-Modified | Implemented in memory (`AssetCache`); DB `asset_cache` table is **not** wired to code | `shared/crawler/assets.py`, `fetcher.py` |
| PostgreSQL persistence | Implemented via psycopg 3 (`PostgresStore`, SQL migrations applied manually) | `store.py`, `database/` |
| Explicit in-memory store | Implemented for development/tests when `USE_MEMORY_STORE=true` | `store.py`, `tests/conftest.py` |
| Dev fixtures for Site Audit auth/project | Implemented, gated by `DEBUG` + `ENABLE_DEV_FIXTURES` | `shared/dev_fixtures.py`, `main.py` |
| Real user auth (Supabase Auth signup/login) | Placeholder; only JWT helper + user lookup exist | `shared/security/authentication.py`; auth feature files stub |
| Site Audit health/summary endpoints (`audit_history.py`, `audit_reports.py`, etc.) | Placeholder | `features/site_audit/*.py` stubs |
| All other Ahrefs-like features (backlinks, keywords, rank tracker, etc.) | Placeholder | `backend/features/*` stubs |
| `global_crawler_runs`, `global_crawler_seeds` tables | Schema exists, **not referenced in Python** | `database/features/global_crawler.sql` |
| Row Level Security policies | Not implemented (`database/policies/.gitkeep` only) | SQL files |
| Rate limiting / API abuse protection | Not implemented (placeholder `rate_limit.py`; domain scheduler only throttles outbound fetches) | `shared/security/rate_limit.py`, `scheduler.py` |
| `GLOBAL_CONCURRENCY` enforcement in global crawler loop | Partially implemented — value is placed in `CrawlPolicy`, but `_run_loop` processes queued URLs sequentially | `features/global_crawler/crawler.py`, `crawl_manager.py` |
| `robots_cache` DB persistence | Store methods exist; `RobotsClient` uses only its in-memory `RobotsCache` | `store.py`, `robots.py` |
| URL fingerprint / `duplicate_url_key` use | Functions exist, but queue dedup uses uniqueness constraints / in-memory keys rather than these hashes | `url_normalizer.py`, `data_reuse.py` |
| `robots.txt` handling via Python stdlib `urllib.robotparser` | Not used; custom parser is implemented instead | `robots.py` imports no `urllib.robotparser` |

### 1.4 Configuration summary (from `backend/config.py`)

Settings are loaded with `python-dotenv` (`load_dotenv(Path(__file__).with_name(".env"))`), then dataclass defaults read `os.getenv`. Actual env values in `.env` are not shown.

| Setting | Default | Consumed by |
| --- | --- | --- |
| `APP_NAME` | `"Ahrefs Clone API"` | FastAPI `title` |
| `APP_VERSION` | `"0.1.0"` | FastAPI `version` |
| `DEBUG` | `false` | Runtime secret validation bypass, crawler default delay, dev fixtures gate |
| `DATABASE_URL` | `""` | `PostgresStore`, `shared/database/connection.py` |
| `SUPABASE_URL` | `""` | `project_ref_from_settings()` (health metadata) |
| `SUPABASE_ANON_KEY` | `""` | Loaded but not referenced by crawler code |
| `SUPABASE_SERVICE_ROLE_KEY` | `""` | Loaded but not referenced by crawler code |
| `JWT_SECRET` | `"change-me-in-production"` | JWT encode/decode, production validation |
| `CRAWLER_ADMIN_SECRET` | `""` | `require_crawler_admin` for global start/stop |
| `ENABLE_DEV_FIXTURES` | `false` | Dev fixture route registration |
| `CORS_ORIGINS` | `"http://localhost:5173"` (comma-separated) | CORS middleware |
| `CRAWLER_INFO_BASE_URL` | `"http://localhost:8000"` | User-agent contact URLs |
| `GLOBAL_SEED_URLS` | empty list (comma-separated) | `GlobalCrawler.start` when no seeds passed |
| `SITE_AUDIT_URLS_PER_MINUTE` | `30` | Site Audit default crawl rate |
| `SITE_AUDIT_MAX_URLS` | `500` | Site Audit default URL cap |
| `SITE_AUDIT_CONCURRENCY` | `2` | Site Audit default worker count |
| `GLOBAL_CONCURRENCY` | `2` | Set in global `CrawlPolicy` (not used to spawn workers) |
| `GLOBAL_MAX_DEPTH` | `5` | Global `CrawlPolicy.max_depth` |
| `FETCH_CONNECT_TIMEOUT` | `10` s | `HttpFetcher` timeout |
| `FETCH_READ_TIMEOUT` | `20` s | `HttpFetcher` read/write timeout |
| `FETCH_MAX_BYTES` | `5_000_000` | `HttpFetcher` page/robots/sitemap body cap |
| `FETCH_MAX_REDIRECTS` | `5` | `HttpFetcher` redirect cap |
| `PAGE_REUSE_TTL_SECONDS` | `86400` | Page reuse freshness TTL |
| `USE_MEMORY_STORE` | `false` | Store backend selection; must be explicitly true to use memory in non-test runs |
| `RENDER_TIMEOUT_MS` | `15000` | Playwright navigation timeout |
| `RENDER_WAIT_UNTIL` | `"domcontentloaded"` | Playwright `wait_until` |
| `RENDER_MAX_CONCURRENCY` | `2` | Renderer concurrency semaphore |
| `GLOBAL_QUEUE_LIMIT` | `10000` | Cap checked when enqueueing seed sitemap URLs |
| `FAILED_URL_MAX_RETRIES` | `3` | Global queue retry cap |

Derived user agents:

- `settings.global_user_agent` → `SEOPlatformBot/1.0 (+{CRAWLER_INFO_BASE_URL}/crawler)`
- `settings.site_audit_user_agent` → `SEOPlatformSiteAudit/1.0 (+{CRAWLER_INFO_BASE_URL}/crawler/site-audit)`

Production startup guard: `validate_runtime_settings()` raises `RuntimeError` when `DEBUG` is false and `JWT_SECRET` is one of `{"", "change-me-in-production", "replace-with-a-long-random-secret", "secret", "changeme"}`. When `DEBUG=true`, validation returns immediately. `init_store()` is called from the FastAPI lifespan; if `USE_MEMORY_STORE` is not truthy, missing `DATABASE_URL`, connection errors, or missing `urls` table raise `StoreInitError` — there is **no automatic fallback to memory**.

---

## 2. Complete Folder and File Explanation

This section documents every non-`frontend/` file currently in the repository. Crawler-critical files get full detail; placeholder scaffold files are still listed by exact path so the map is complete. `__pycache__` folders and `.venv/` are generated artifacts and are excluded.

### 2.1 Repository root

| Path | Purpose / notes |
| --- | --- |
| `README.md` | Project overview, structure (`frontend/`, `backend/`, `database/`, `tests/`, `docs/`), quick start pointer to `docs/SETUP_GUIDE.md`, and links to existing docs. |
| `.gitignore` | Present at root; ignores environment/build artifacts. (Repository is not currently a git repository per environment metadata.) |
| `pytest.ini` | Pytest config: `pythonpath = backend`, `testpaths = tests`, `asyncio_mode = auto`, ignores `DeprecationWarning`. |
| `.venv/` | Local Python virtual environment used to run pytest; not application source. |
| `.pytest_cache/` | Generated pytest state; not application source. |
| `frontend/` | Existing React + Vite UI described by README. Not inspected or modified for this crawler documentation; out of scope. |

### 2.2 Backend entry point, configuration, and dependency list

#### `backend/config.py` — Category: Configuration (crawler-critical)

- **Purpose:** Load environment variables / `backend/.env` and expose a single `Settings` dataclass plus production secret validation.
- **Key functions/classes:**
  - `_get_list(name, default)` — comma-separated env string → list of non-empty trimmed items.
  - `_get_bool(name, default="false")` — truthy for `1`, `true`, `yes`, `on` (case-insensitive).
  - `Settings` dataclass — all runtime settings listed in Section 1.4; properties `global_user_agent`, `site_audit_user_agent`.
  - `PLACEHOLDER_JWT_SECRETS` — set of rejected placeholder JWT secrets for non-debug runs.
  - `validate_runtime_settings(cfg=None)` — raises `RuntimeError` for placeholder `JWT_SECRET` when `DEBUG` is false.
  - Module-level `settings = Settings()`.
- **Called by:** `main.py` (lifespan, title/version/CORS/routes), `crawler.py` (both features), `fetcher.py`, `renderer.py`, `scheduler` users, `store.py`, `admin.py`, `authentication.py`, `connection.py`.
- **Inputs/Outputs:** Environment variables → settings attributes; `validate_runtime_settings` returns `None` or raises.
- **Failure impact:** Missing/malformed integer or float env values raise at import time; placeholder secret blocks non-debug startup; wrong `DATABASE_URL`/`USE_MEMORY_STORE` fails `init_store()`.

#### `backend/main.py` — Category: Application entry point

- **Purpose:** Create the FastAPI app, run startup lifecycle checks, expose health and crawler-info pages, include routers.
- **Key functions:**
  - `lifespan(app)` — `validate_runtime_settings()` then `await init_store()`; yields. Startup failures abort app start.
  - `health_check()` → `GET /health` — `{"status": "ok" | "degraded", "database": await database_health()}`.
  - `database_health_check()` → `GET /health/db` — returns `database_health()` payload.
  - `crawler_info()` → `GET /crawler` — HTML info page for `SEOPlatformBot` (user-agent, robots token, policy statements).
  - `site_audit_crawler_info()` → `GET /crawler/site-audit` — HTML info page for `SEOPlatformSiteAudit`.
  - `register_routers()` — includes `features.global_crawler.routes.router`, `features.site_audit.routes.audit_router`, `features.site_audit.routes.router`; if `settings.DEBUG and settings.ENABLE_DEV_FIXTURES`, also mounts `POST /api/dev/fixtures/site-audit`.
- **Other setup:** CORS middleware (`allow_origins=settings.CORS_ORIGINS`, credentials allowed, all methods/headers).
- **Called by:** Uvicorn / tests (`from main import app`).
- **Failure impact:** Unhandled errors here prevent the server from starting; if `init_store()` fails, no routes are served.

#### `backend/requirements.txt` — Category: Dependencies

Pinned-free package list:

`fastapi`, `uvicorn[standard]`, `pydantic`, `python-dotenv`, `python-multipart`, `supabase`, `psycopg[binary]`, `httpx`, `httpcore`, `beautifulsoup4`, `lxml`, `playwright`, `python-jose[cryptography]`, `passlib[bcrypt]`, `pytest`, `pytest-asyncio`.

Actual crawler usage is documented in Section 3. Note: `python-multipart`, `supabase`, and `passlib[bcrypt]` are in the requirements file but are **not imported by any current crawler or route code**.

#### `backend/.env.example` — Category: Example configuration

Template with variable names and placeholder values: `APP_NAME`, `DEBUG`, `CORS_ORIGINS`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET`, `CRAWLER_ADMIN_SECRET`, `ENABLE_DEV_FIXTURES`, `CRAWLER_INFO_BASE_URL`, `GLOBAL_SEED_URLS`, `SITE_AUDIT_URLS_PER_MINUTE`, `SITE_AUDIT_MAX_URLS`, `SITE_AUDIT_CONCURRENCY`, `USE_MEMORY_STORE`, `RENDER_TIMEOUT_MS`, `RENDER_WAIT_UNTIL`, `RENDER_MAX_CONCURRENCY`. The example sets `USE_MEMORY_STORE=true` for local convenience; production requires PostgreSQL unless explicitly overridden.

#### `backend/.env` — Category: Local secrets (existence noted only)

A local environment file exists (613 bytes). Its contents are **intentionally not read into or reproduced in this document** because it may contain credentials.

### 2.3 `backend/shared/crawler/` — Shared crawl engine files

#### `backend/shared/crawler/models.py` — Category: Data models

- **Purpose:** Dataclasses shared across both crawlers.
- **Contents:**
  - `utcnow()` — timezone-aware UTC now.
  - `FetchResult` — outcome of one HTTP fetch: `requested_url`, `final_url`, `status_code`, `headers`, `content` (bytes), `content_type`, `redirect_chain`, `elapsed_ms`, `error`, `blocked_reason`, `truncated`; properties `ok` (no error, status present, no blocked reason) and `text` (decodes bytes using charset from content-type, fallback UTF-8 with replacement).
  - `ParsedLink` — `url`, `anchor_text`, `rel`, `nofollow`, `is_internal`.
  - `ParsedImage` — `src`, `alt`.
  - `ParsedPage` — `url`, `title`, `meta_description`, `canonical_url`, `robots_meta`, `headings` (`h1`..`h6` lists), `images`, `links`, `stylesheets`, `scripts`, `base_url`.
  - `CrawlPolicy` — per-crawler knobs: `name`, `user_agent`, `robots_token`, `concurrency`, `urls_per_minute`, `default_delay_seconds`, `max_urls`, `max_depth`, `reuse_ttl_seconds`, `discover_external`, `stay_on_host`, `include_subdomains`, `follow_nofollow`, `render_js`, `cache_assets`, `max_asset_fetches` (default 20).
  - `CrawlOutcome` — result for one URL: `url`, `normalized_url`, `status`, `http_status`, `final_url`, `redirect_chain`, `parsed`, `content_hash`, `reused`, `changed`, `error`, `robots_blocked`, `fetched_at`, `discovered_urls`, `external_urls`, `rendered`.
- **Callers:** Every crawler module imports from here.
- **Failure impact:** Field/semantics changes ripple through storage, audit serialization, and tests.

#### `backend/shared/crawler/statuses.py` — Category: Status constants

- **Constants:** `FETCHED_SUCCESSFULLY="fetched_successfully"`, `FAILED="failed"`, `BLOCKED_BY_SSRF="blocked_by_ssrf"`, `BLOCKED_BY_ROBOTS="blocked_by_robots"`, `SKIPPED="skipped"`, `PENDING="pending"`, `RETRYING="retrying"`, `ROBOTS_UNAVAILABLE="robots_unavailable"`.
- **Sets/helpers:** `SUCCESS_STATUSES={fetched_successfully}`, `RETRYABLE_STATUSES={failed, robots_unavailable, retrying}`, `DISCOVERY_STATUSES={None,"discovered","queued",pending}`; `is_successful_crawl(status)`, `is_retryable_outcome(status)`, `counts_as_failure(status)` (true for any non-empty status that is neither successful nor `skipped`/`pending`).
- **Callers:** `crawl_manager.py`, `features/global_crawler/crawler.py`, `features/global_crawler/indexer.py`, `features/site_audit/crawler.py`, `tests/test_crawler_regressions.py`.
- **Failure impact:** Controls whether queue items count as success, get retried, or are written as audit issues.

#### `backend/shared/crawler/runtime.py` — Category: Runtime dependency container

- **Purpose:** Process-wide swappable objects (resolver, per-kind fetchers, renderer) so tests can inject deterministic doubles.
- **Functions:** `get_resolver()`, `set_resolver(resolver)`, `get_fetcher(kind="global")` (lazily creates `HttpFetcher` with the matching user agent; kinds `"global"` and `"audit"`), `set_fetcher(kind, fetcher)`, `get_renderer()` (lazily creates `PageRenderer(resolver=_resolver)`), `set_renderer(renderer)`, `reset_runtime()` (resets resolver/fetchers/renderer and resets the store to a fresh `MemoryStore` via `reset_store()`).
- **Callers:** `crawl_manager.py`, feature crawlers, `main.py` indirectly, test fixtures.
- **Failure impact:** Shared mutable global state; `reset_runtime()` replaces the store with a new empty `MemoryStore`, which matters for test isolation.

#### `backend/shared/crawler/store.py` — Category: Persistence layer (crawler-critical; largest crawler file)

- **Purpose:** Defines the storage contract (`CrawlStore` Protocol), an in-memory implementation (`MemoryStore`), and a PostgreSQL implementation (`PostgresStore`). Selected by `init_store()`.
- **Top-level helpers:**
  - `_id()` → UUID4 string; `_now()` → ISO timestamp string for memory records.
  - `memory_store_enabled()` — `settings.USE_MEMORY_STORE` truthiness.
  - `merge_url_record(existing, normalized_url, fields)` — merges URL fields preserving existing persisted values, monotonically upgrading `crawl_status` from discovery states, keeping minimum depth, OR-ing `is_seed`, preserving max inlink/error counters unless explicitly overridden.
  - `StoreInitError(RuntimeError)`.
  - `CrawlStore` Protocol — required async methods:
    - users/projects: `get_user`, `upsert_user`, `get_project`, `upsert_project`
    - public web: `upsert_domain`, `get_domain`, `list_domains`, `upsert_website`, `upsert_url`, `get_url`, `list_urls`, `upsert_page`, `get_page_by_url`, `list_pages`, `upsert_link`, `list_links`, `add_snapshot`, `latest_snapshot`, `add_history`, `list_history`
    - queue/robots: `enqueue`, `list_queue`, `update_queue_item`, `get_robots_cache`, `set_robots_cache`
    - site audit: `create_project_crawl`, `get_project_crawl`, `update_project_crawl`, `upsert_project_crawl_url`, `list_project_crawl_urls`, `add_audit_result`, `list_audit_results`, `list_project_crawls`
    - stats: `stats`
- **`MemoryStore`:** Dict/list-backed async store guarded by an `asyncio.Lock`. Contains `users`, `projects`, `domains`, `websites`, `urls`, `pages`, `links`, `queue`, `history`, `snapshots`, `robots_cache`, `project_crawls`, `project_crawl_urls`, `audit_results`. `enqueue` deduplicates by `(queue_name, normalized_url, project_crawl_id)`, raises priority, keeps active statuses, and re-queues completed/failed/skipped items only when `recrawl=True`. `list_queue` sorts by `(-priority, created_at)`. `stats()` returns counts of domains, websites, urls, pages, links, queue, history, snapshots.
- **`PostgresStore`:** Each public method runs a synchronous psycopg 3 connection inside `asyncio.to_thread` (`_fetchone`, `_fetchall`, `_execute` wrappers around sync helpers that commit and close via context manager). `tables_ready()` checks `information_schema.tables` for table `urls`. Uses `ON CONFLICT` upserts for `urls(normalized_url)`, `pages(url_id)`, `links(source_url, target_url)`, `crawl_queue(queue_name, normalized_url, queue_scope)`, `robots_cache(origin, user_agent)`, `project_crawl_urls(project_crawl_id, normalized_url)`. `upsert_link` increments `urls.inlink_count` only when the link row is newly inserted (`xmax = 0`). `list_audit_results` orders by `created_at`. It does **not** apply migrations.
- **Store accessors:** `get_store()` — returns current store; if none and `USE_MEMORY_STORE` is truthy lazily creates `MemoryStore`; otherwise raises `StoreInitError`. `set_store(store)`, `reset_store()` (sets a fresh `MemoryStore` and returns it), `init_store()` (always creates `MemoryStore` if memory mode; otherwise requires `DATABASE_URL`, constructs `PostgresStore`, verifies `tables_ready()` and raises `StoreInitError` on connection failure or missing tables).
- **Callers:** feature crawlers, routes, authentication, dev fixtures, main lifespan, tests.
- **I/O:** Reads/writes tables in Section 7; memory mode keeps everything process-local and non-persistent.
- **Failure impact:** Every crawler/route operation depends on this; storage exceptions bubble to route handlers or the crawler loops.

#### `backend/shared/crawler/fetcher.py` — Category: HTTP fetching (crawler-critical)

- **Purpose:** Async HTTP(S) fetching with SSRF validation, DNS-pinned connections, manual redirect handling, retries, timeouts, byte limits, content-type allow lists, and asset cache integration.
- **Constants:**
  - Page types: `PAGE_CONTENT_TYPES = ("text/html", "application/xhtml+xml")`; missing content-type allowed; types starting with hints in `BLOCKED_CONTENT_HINTS` (`application/zip`, executables, `application/octet-stream`, `application/pdf`, `audio/`, `video/`) rejected.
  - `ROBOTS_CONTENT_TYPES = ("text/plain", "text/html", "application/octet-stream")`; `SITEMAP_CONTENT_TYPES` includes XML, text, gzip types.
  - `RETRY_STATUSES = {429, 500, 502, 503, 504}`.
  - `ASSET_MAX_BYTES = 2_000_000`.
- **Classes/functions:**
  - `SafeTransport(httpx.AsyncBaseTransport)` — wraps transport; validates target URL before and after each request.
  - `_content_type_allowed(purpose, content_type)` — purpose-aware allow list (`robots`, `sitemap`, `asset`, otherwise page).
  - `_retry_after_seconds(headers)` — numeric `Retry-After` parsing only (HTTP-date form not parsed here).
  - `HttpFetcher`:
    - Constructor builds an `httpx.AsyncClient` with `follow_redirects=False`, `trust_env=False`, custom `User-Agent` and `Accept`, configured timeouts. If no transport is supplied, uses `build_pinned_transport(resolver)`; unless `skip_safety_checks=True`, wraps it in `SafeTransport`. Holds an `AssetCache`, a small `_cache` for robots/sitemap results, and `max_retries=3`, `retry_backoff_seconds=0.5` by default.
    - `fetch(url, purpose="page", check_robots=True)` — normalizes URL; serves cached robots/sitemap results; serves fresh asset cache entries for `purpose="asset"`; runs `_fetch_with_redirects`; maps `TargetBlockedError` → `blocked_reason="ssrf_blocked"`, `httpx.TimeoutException` → `error="timeout"`, `httpx.HTTPError` → its string; records `elapsed_ms`; caches successful robots/sitemap results and stores successful HTTP 200 asset responses in `AssetCache`.
    - `_fetch_with_redirects(url, purpose)` — loops up to `max_redirects + 1`; detects redirect loops; validates each hop; for assets adds conditional headers and converts HTTP 304 into a 200 `FetchResult` from cache; handles `301,302,303,307,308`, missing location (`redirect_missing_location`), invalid location (`invalid_redirect`), more than allowed redirects (`too_many_redirects`), disallowed content type (`unsupported_content_type`, `blocked_reason` set), oversized bodies (`error="response_too_large"`, `truncated=True`).
    - `_request_with_retries(url, extra_headers)` — retries retryable statuses and `httpx.TimeoutException`/`httpx.NetworkError` with exponential backoff `retry_backoff_seconds * 2**attempt`, honoring numeric `Retry-After` as a minimum delay.
    - `_stream_once(url, extra_headers)` — streams GET chunks up to `ASSET_MAX_BYTES` for asset requests (detected by `extra_headers is not None`) or `max_bytes`; truncates at limit.
    - `aclose()`.
  - `MappingFetcher` — deterministic in-memory fetcher for tests/local fixtures: pages dict keyed by URL, records `calls`, validates targets via `validate_public_target`, simulates 404 when absent, supports error/blocked payloads, redirect statuses with location resolution, and string/bytes bodies.
- **Called by:** `runtime.get_fetcher`, `RobotsClient`, `SharedCrawlEngine`, `discover_sitemap_page_urls`, tests.
- **Failure impact:** Network/robots/asset failures surface as `FetchResult.error`/`blocked_reason`; `CrawlOutcome.status` becomes `failed` or `blocked_by_ssrf`; global queue retries.

#### `backend/shared/crawler/crawl_manager.py` — Category: Orchestration (crawler-critical)

- **Purpose:** `SharedCrawlEngine` — crawl one URL end-to-end under a `CrawlPolicy`.
- **Key methods:**
  - `__init__(store, fetcher, policy, scheduler=None, robots_client=None, renderer=None)` — creates a `DomainScheduler` from policy defaults and a `RobotsClient(fetcher, policy.robots_token)` if not supplied.
  - `scope_allows(url)` — returns True unless `policy.stay_on_host` is set; then `in_scope(url, stay_on_host, include_subdomains)`.
  - `crawl_url(url, depth=0, allow_reuse=True)` — main flow detailed in Section 5.3.
  - `_persist_page(outcome, html, host, depth)` — upserts website/domain/url/page/link rows, recalculates recrawl interval, updates `freshness_seconds` and `next_crawl_at`, adds a `page_snapshots` row when the content hash is new/changed.
  - `_cache_page_assets(parsed)` — collects stylesheets, scripts, image sources; fetches up to `policy.max_asset_fetches` assets after robots check; exceptions ignored.
  - `_record_history(outcome)` — writes a `crawl_history` row for every terminal path (invalid URL, depth/scope skip, SSRF block, robots unavailable/block, reuse, fetch failure, normal completion).
- **Callers:** `GlobalCrawler._run_loop` / `_discover_seed_sitemaps`, `SiteAuditCrawler.run`, tests.
- **Failure impact:** Exceptions inside `crawl_url` propagate to callers; `GlobalCrawler` catches them per item, `SiteAuditCrawler` marks the crawl `failed`.

#### `backend/shared/crawler/robots.py` — Category: robots.txt compliance (custom parser)

- **Purpose:** Fetch, parse, cache, and evaluate robots.txt rules per origin/user-agent token without `urllib.robotparser`.
- **States:** `FETCHED_SUCCESSFULLY="fetched_successfully"`, `NOT_FOUND`, `TEMPORARILY_UNAVAILABLE`, `FETCH_ERROR`, `INVALID_RESPONSE`; `TEMPORARY_FETCH_STATES = {temporarily_unavailable, fetch_error, invalid_response}`, `CACHEABLE_FETCH_STATES = {fetched_successfully, not_found}`.
- **Dataclasses:** `RobotsRule(allow, pattern, length)`, `RobotsGroup(agents, rules, crawl_delay)`, `RobotsPolicy(user_agent, groups, sitemaps, fetched_ok, allow_all, deny_all, raw_text, fetch_state, fetch_error, status_code)`.
  - `RobotsPolicy.crawl_delay()` — crawl delay from the best matching group.
  - `temporarily_unavailable()`; `can_fetch(url)` — denies on temporary failure or `deny_all`, allows on `allow_all`, matches path+query against the longest matching rule (ties prefer Allow), allows when no rule matches.
  - `_best_group()` — merges groups whose agent token matches user agent (exact or prefix) first, else `*` groups.
- **Functions:** `_merge_groups`, `_rule_matches` (wildcard `*` and `$` end anchor), `looks_like_invalid_robots` (HTML-like responses), `parse_robots_txt(text, user_agent)` (groups, `Disallow`/`Allow`/`Crawl-delay`, collects `Sitemap` lines, empty Disallow ignored, HTML doctype/html/head → `INVALID_RESPONSE`), `policy_for_status(status_code, user_agent, error)` (4xx → `allow_all` + `NOT_FOUND`; 5xx → `TEMPORARILY_UNAVAILABLE`; timeout errors → `TEMPORARILY_UNAVAILABLE`; other errors → `FETCH_ERROR`).
- **Classes:** `RobotsCache(ttl_seconds=86400)` — in-memory dict keyed `origin|user_agent`; cache TTL 24h for cacheable states, 30 seconds otherwise. `RobotsClient(fetcher, user_agent, cache=None)` — `policy_for(url)` fetches `{origin}/robots.txt` with `purpose="robots"` and caches it; `allowed(url)` returns `(policy.can_fetch(url), policy)`.
- **Callers:** `SharedCrawlEngine`, `GlobalCrawler._discover_seed_sitemaps`, `SiteAuditCrawler._discover_sitemaps`, tests.
- **Failure impact:** Temporary robots failures produce `robots_unavailable` outcomes (retryable) rather than bypassing restrictions; disallowed URLs become `blocked_by_robots`.

#### `backend/shared/crawler/scheduler.py` — Category: Politeness / rate control

- **Purpose:** Serialize requests per domain honoring `Crawl-delay`, configured rate (`urls_per_minute`), and adaptive backoff.
- **Classes:**
  - `DomainState` — `lock`, `next_allowed_at`, `delay_multiplier`, `consecutive_errors`, `last_status`.
  - `DomainScheduler(default_delay_seconds=1.0, urls_per_minute=None, max_multiplier=32.0)`:
    - `min_interval(crawl_delay)` = `max(default_delay_seconds, crawl_delay or 0, 60/urls_per_minute if configured)`.
    - `acquire(domain, crawl_delay)` — awaits per-domain lock, sleeps until `next_allowed_at`.
    - `release(domain, crawl_delay, status_code, retry_after)` — updates multiplier via `record_status`, computes interval `min_interval * multiplier`, extends to `retry_after` if larger, sets `next_allowed_at`, releases lock.
    - `record_status(state, status_code)` — `None`: ×1.5; `429`: ×2 (min 2.0); `>=500`: ×1.5; `>=400`: ×1.2; success: resets consecutive errors and ×0.9 down to 1.0; capped at `max_multiplier`.
    - `snapshot()` — diagnostic multipliers/statuses.
- **Callers:** `SharedCrawlEngine` (created internally; acquire/release around fetches).
- **Failure impact:** Incorrect intervals slow crawling or violate politeness; exception before `release` would leave a domain lock held (current code releases in `finally`).

#### `backend/shared/crawler/safety.py` — Category: SSRF protection

- **Purpose:** DNS resolution and public-IP validation to prevent crawler access to local/private/metadata resources.
- **Constants:** `BLOCKED_HOSTNAMES` (localhost, metadata hosts, kubernetes, etc.), `BLOCKED_METADATA_IPS` (`169.254.169.254`, `169.254.170.2`, `100.100.100.200`, `fd00:ec2::254`), `BLOCKED_SUFFIXES` (`.localhost`, `.local`, `.internal`, `.intranet`, `.corp`, `.home`, `.lan`, `.localdomain`).
- **Functions:**
  - `is_public_ip(value)` — IPv4-mapped IPv6 normalization, rejects blocked metadata IPs, multicast, unspecified, reserved, private, loopback, link-local; requires `is_global`.
  - `hostname_is_blocked(hostname)`.
  - `resolve_hostname(hostname)` — `socket.getaddrinfo` stream results, unique IP strings; raises `TargetBlockedError` on DNS failure.
  - `validate_hostname_or_ip(hostname, resolver=None)` — rejects blocked names, literal non-public IPs, non-public DNS answers (any private answer rejects all), empty answers.
  - `validate_public_target(url, resolver=None)` — requires `http`/`https`, hostname present; returns validated IPs.
  - `assert_redirect_target_safe(url, resolver=None)` — alias wrapper around `validate_public_target`.
- **`TargetBlockedError(ValueError)`.**
- **Callers:** `crawl_manager.py`, `fetcher.py`, `pinned_transport.py`, `renderer.py`, `MappingFetcher`, tests.
- **Failure impact:** `TargetBlockedError` maps to `blocked_by_ssrf` outcomes / `ssrf_blocked` fetch results; resolver/check bug is security-critical.

#### `backend/shared/crawler/pinned_transport.py` — Category: SSRF defense-in-depth / transport

- **Purpose:** Custom httpcore backend that resolves each hostname immediately before connect, validates every IP, and connects TCP to a verified public IP while keeping original host for HTTP `Host`/TLS SNI.
- **Classes/functions:** `PinningNetworkBackend(httpcore.AsyncNetworkBackend)` — `connect_tcp` validates hostnames via `validate_hostname_or_ip`, iterates validated IPs calling inner backend `connect_tcp(ip, port, ...)`, checks peer address (`get_extra_info("server_addr" or "peername")`) is public, records `last_connect_host`/`last_pinned_ip`; `connect_unix_socket` raises `TargetBlockedError`; `sleep` delegates. `_peer_ip(stream)` helper. `build_pinned_transport(resolver, verify=True)` builds `httpx.AsyncHTTPTransport(..., http1=True, http2=False)` and injects backend into `transport._pool._network_backend`.
- **Callers:** `HttpFetcher.__init__` (when no custom transport supplied), `tests/test_dns_pinning.py`.
- **Failure impact:** Falls back to raising if all validated IPs fail; if injection breaks due to httpx internals change, pinning silently may not apply — tests exist for connect-time rebinding.

#### `backend/shared/crawler/renderer.py` — Category: Optional JS rendering

- **Purpose:** Optional Playwright Chromium rendering shared by both crawlers, with SSRF guards on navigation and subresources.
- **Functions/classes:**
  - `html_needs_render(html)` — returns True when HTML contains `<script` and, after removing script/style tags, fewer than 80 alphanumeric characters remain (JS shell heuristic).
  - `PageRenderer(resolver=None, timeout_ms, wait_until, max_concurrency)` — lazy `async_playwright` import; single reused Chromium (`headless=True`, `--disable-dev-shm-usage`); semaphore bound; `start()` / `aclose()`; `render(url, user_agent)` validates initial URL, creates context/page, installs `page.route("**/*", _guard)` allowing `data:`, `blob:`, `about:` and validating every other URL, navigates, validates final URL, returns HTML as `FetchResult` (status/response headers, `error="blocked_subresource"` if blocked subresources and no HTML, or `render_failed: ...`). Sets `available=False` if Playwright import fails.
  - `FakeRenderer(pages, resolver)` — deterministic test renderer returning configured HTML with target validation.
- **Callers:** `runtime.get_renderer`, `SharedCrawlEngine.crawl_url`, `features/site_audit/javascript_rendering.py`, tests.
- **Failure impact:** Renderer exceptions are caught in `crawl_url`? (Note: `crawl_url` calls `renderer.render` without a try/except, so a `PageRenderer.render` failure would propagate; `PageRenderer.render` itself catches exceptions and returns an error `FetchResult`; `start()` failures raise `RuntimeError`.) If Playwright browser binaries are missing, `render` returns an error `FetchResult` and the crawler continues with static HTML.

#### `backend/shared/crawler/assets.py` — Category: Static asset cache

- **Purpose:** Content-type allow list and in-memory asset cache with HTTP cache validators.
- **Constants:** `ASSET_CONTENT_TYPES` (CSS, JS, common images, fonts), `EXECUTABLE_HINTS`.
- **Functions/classes:** `is_asset_content_type(content_type)` — allows listed types or `image/*`/`font/*`, rejects executable hints; `cache_control_max_age(header)` — parses `max-age`, treats `no-store`/`no-cache` as 0; `AssetCache(default_ttl_seconds=3600, max_entries=2000)` — `get`, `get_fresh` (returns payload with `fresh` boolean), `conditional_headers` (`If-None-Match`, `If-Modified-Since`), `store_fetch` (computes TTL from `Cache-Control`, stores status, headers, content, validators, timestamps, size; evicts oldest when full), `stats`; `parse_http_date(value)` helper.
- **Callers:** `HttpFetcher` (`asset_cache`), `crawl_manager._cache_page_assets`, tests.
- **Failure impact:** Cache only affects asset refetch efficiency; DB `asset_cache` table is not used by this class.

#### `backend/shared/crawler/parser.py` — Category: HTML parsing

- **Purpose:** Extract SEO metadata and link/asset references using BeautifulSoup with the `lxml` parser.
- **Functions:** `_soup(html)`; `extract_metadata(html, page_url)` — resolves optional `<base href>`, extracts `<title>`, meta description (`name=description` or `property=og:description`), robots meta, canonical link (normalized against base/page URL), headings `h1`..`h6` text lists, anchors (dedup normalized URLs, `rel`, `nofollow` if `nofollow` in rel, `is_internal` comparing hostname), stylesheet links, script `src`s, images (uses `src` or `data-src`, normalized, dedup, `alt`); returns `ParsedPage`. `parse_html(html, page_url)` public entry point.
- **Callers:** `SharedCrawlEngine`, `tests/test_parser.py`.
- **Failure impact:** Parsing errors propagate to `crawl_url`; malformed HTML is handled by BeautifulSoup's tolerant parser.

#### `backend/shared/crawler/url_normalizer.py` — Category: URL canonicalization (crawler-critical)

- **Purpose:** Validate/normalize candidate URLs to a canonical form for deduplication and scope checks.
- **Constants:** `ALLOWED_SCHEMES={"http","https"}`, `ALLOWED_PORTS={80,443}`, `TRACKING_PARAMS` (`fbclid`, `gclid`, `dclid`, `msclkid`, `mc_cid`, `mc_eid`, `igshid`, `yclid`, `_ga`, `_gl`), `TRACKING_PREFIXES=("utm_",)`, `SKIP_PREFIXES` (`javascript:`, `mailto:`, `tel:`, `data:`, `ftp:`, `file:`, `blob:`).
- **Functions:** `_is_tracking_param`, `_decode_unreserved`, `_normalize_path` (dot-segment collapse, percent-encoding normalization, trailing slash preservation), `_normalize_query` (drops tracking params, sorts pairs, re-encodes), `normalize_url(raw_url, base_url=None)` → canonical string or `None` (resolves relative URLs, rejects credentials, lowercases/IDNA-encodes host, strips fragment and default ports, rejects non-80/443 ports), `url_fingerprint(normalized_url)` → SHA-256 hex, `hostname_of(url)`, `origin_of(url)` (`scheme://netloc`), `is_same_host(url, host, include_subdomains=False)`, `is_homepage(url)` (path `/` and no query).
- **Callers:** almost every crawler module and tests.
- **Failure impact:** Over-rejecting drops valid URLs; under-normalizing creates duplicates. Changes affect scope, queue dedup, and page lookups.

#### `backend/shared/crawler/url_discovery.py` — Category: URL discovery (links + sitemaps)

- **Purpose:** Extract crawlable URLs from parsed pages and discover URLs from robots `Sitemap:` directives, `/sitemap.xml`, sitemap indexes, and gzipped XML.
- **Functions:** `in_scope(url, host, include_subdomains=False)`; `discover_from_page(parsed, scope=None, follow_nofollow=False)` → `(internal, external)` (skips nofollow unless configured, dedups, routes canonical URL into internal if in scope); `sitemap_urls_from_robots(robots_text, origin)` (parses `Sitemap:` lines and always adds default `/sitemap.xml`); `_local_name(tag)`; `maybe_decompress(content, content_type)` (gzip magic/type → decompress, fallback original); `parse_sitemap(content, content_type)` → `(page_urls, nested_sitemap_urls)` using `xml.etree.ElementTree`, handles `sitemapindex`; `unique_normalized(urls, base_url=None)`; `host_of(url)` alias; `discover_sitemap_page_urls(fetcher, start_url, robots_allowed=None, host=None)` — fetches robots.txt, collects sitemap candidates, breadth-first processes sitemap queue with dedup, host filter, optional `robots_allowed` callback, and fetches with `purpose="sitemap"`.
- **Callers:** `crawl_manager.py`, feature crawlers, tests.
- **Failure impact:** Exceptions inside fetcher calls are caller-visible; feature crawlers have no try/except around initial sitemap discovery in `start`/`run` (route catches `ValueError` only). Sitemap parse failures return empty lists.

#### `backend/shared/crawler/data_reuse.py` — Category: Deduplication / freshness / recrawl policy

- **Purpose:** Content hashing, change detection, freshness checks, and recrawl interval selection.
- **Functions:** `utcnow()`; `content_hash(content: bytes|str)` → SHA-256 hex; `detect_content_change(previous_hash, current_hash)`; `is_fresh(last_crawled_at, ttl_seconds, now=None)`; `should_reuse_page(page, ttl_seconds, now=None)` — requires page exists, `http_status` present and `<400`, `content_hash` present, and `last_successful_crawl_at or last_crawled_at` fresh within TTL; `duplicate_url_key(normalized_url)` → SHA-256 hex; `recrawl_interval_hours(is_homepage, inlink_count, changed_recently)` — base 24h homepage, 48h if inlinks >=20, 72h if >=5, else 168h; halved (minimum 12h) when changed recently.
- **Callers:** `crawl_manager.py`, `features/global_crawler/crawler.py`, `priority.py`, tests.
- **Failure impact:** Controls page reuse (stale data served or unnecessary refetch) and recrawl cadence.

### 2.4 Other backend shared modules

#### `backend/shared/security/authentication.py` — Category: Security / JWT (crawler-adjacent, implemented)

- **Purpose:** JWT creation/verification and project-ownership enforcement for Site Audit routes.
- **Functions:**
  - `create_access_token(user_id, expires_minutes=720)` — HS256 JWT with `sub` and `exp`, signed with `settings.JWT_SECRET` (`python-jose`).
  - `decode_access_token(token)` — decodes/validates JWT.
  - `get_current_user(credentials=Depends(HTTPBearer(auto_error=False)))` — requires `Bearer` token, returns matching user record from `get_store().get_user(user_id)`; 401 on missing/invalid token or unknown user.
  - `require_project_owner(project_id, user)` — loads project from store; 404 if missing, 403 if `owner_id != user.id`, else returns project.
- **Callers:** `features/site_audit/routes.py`, `shared/dev_fixtures.py`, tests.
- **Failure impact:** Misconfigured `JWT_SECRET` invalidates tokens; ownership check failures return 401/403/404.

#### `backend/shared/security/admin.py` — Category: Security / admin gate (crawler-critical)

- **Purpose:** Temporary shared-secret gate for global crawler control routes.
- **Function:** `require_crawler_admin(x_crawler_admin_secret=Header(None, alias="X-Crawler-Admin-Secret"))`:
  - If `settings.CRAWLER_ADMIN_SECRET` is empty → HTTP 503 ("Global crawler start is disabled until CRAWLER_ADMIN_SECRET is configured").
  - If provided secret missing or not equal (constant-time `hmac.compare_digest`) → HTTP 401 ("Crawler admin secret required").
  - Returns `None` on success.
- **Docstring note:** Explicitly described as a temporary development control, not a replacement for Supabase Auth or project-level authorization.
- **Callers:** `features/global_crawler/routes.py` (`POST /start`, `POST /stop`).
- **Failure impact:** Unset secret blocks start/stop; wrong secret returns 401.

#### `backend/shared/database/connection.py` — Category: Database connectivity (implemented)

- **Purpose:** Synchronous psycopg 3 connections executed in worker threads (comment: Windows default event loops cannot run psycopg async mode); health payloads without secrets.
- **Functions:** `project_ref_from_settings()` (derives Supabase project ref from `SUPABASE_URL` hostname or `DATABASE_URL` username `postgres.<ref>`), `connect_sync()` (requires `DATABASE_URL`, `row_factory=dict_row`, `connect_timeout=15`), `connection_sync()` context manager, `ping_sync()` (runs `SELECT current_database(), current_user`, `SELECT 1`, commits, returns `{"ok": True, "database", "project_ref"}`), `ping()` (async wrapper, bool, swallows exceptions), `database_health()` — when `USE_MEMORY_STORE` truthy returns `{"ok": True, "store": "memory", "project_ref", "detail": ...}`; otherwise calls `ping_sync` in thread and returns payload with `"store": "postgres"` or `{"ok": False, "store": "postgres", "project_ref", "detail": str(exc)}`.
- **Callers:** `main.py` (`/health`, `/health/db`), `tests/test_postgres_integration.py`.
- **Failure impact:** Health endpoint reports `degraded` when DB ping fails; does not crash the app.

#### `backend/shared/dev_fixtures.py` — Category: Development fixtures (implemented, gated)

- **Purpose:** Create a development user + project and issue a JWT so Site Audit can be exercised locally before real auth/project provisioning exists.
- **Function:** `seed_site_audit_fixture(root_url="https://example.com/")` — creates UUIDs, `upsert_user({"id", "email": "<prefix>-dev-audit-owner@example.local"})`, `upsert_project({"id", "owner_id", "name": "Development Site Audit Project", "root_url"})`, `create_access_token(user["id"])`; returns `user_id`, `project_id`, `root_url`, `access_token`, `note`.
- **Callers:** `POST /api/dev/fixtures/site-audit` in `main.py`, registered only if `settings.DEBUG and settings.ENABLE_DEV_FIXTURES`; inside the handler the same condition is rechecked (404 otherwise).
- **Failure impact:** Only a debug convenience; production defaults keep it unregistered.

#### Remaining `backend/shared/` placeholder files (all Category: Scaffold placeholders)

Each file defines a single async function named after the module, accepting `**kwargs` and raising `NotImplementedError("<Name> is not implemented yet")`. None are imported by the crawler code.

| Directory | Files |
| --- | --- |
| `backend/shared/database/` | `queries.py` |
| `backend/shared/data_manager/` | `data_checker.py`, `data_reuse.py`, `duplicate_checker.py`, `freshness.py`, `incremental_update.py` |
| `backend/shared/jobs/` | `job_manager.py`, `scheduler.py`, `worker.py` |
| `backend/shared/security/` | `permissions.py`, `rate_limit.py`, `validation.py` |
| `backend/shared/utilities/` | `cache.py`, `constants.py`, `helpers.py`, `logger.py` |

### 2.5 `backend/features/global_crawler/` (implemented)

#### `backend/features/global_crawler/crawler.py` — Category: Global crawler orchestration

- **Constants:** `QUEUE_NAME = "global"`, `SOURCE = "SEOPlatformBot"`.
- **Class `GlobalCrawler`:**
  - State attributes: `running`, `stop_requested`, `task`, `started_at`, counters (`urls_crawled`, `urls_failed`, `urls_skipped`, `urls_blocked`), `max_urls`, `last_error`, `render_js`, `run_id`.
  - `policy()` → `CrawlPolicy(name="SEOPlatformBot", user_agent=settings.global_user_agent, robots_token="SEOPlatformBot", concurrency=settings.GLOBAL_CONCURRENCY, urls_per_minute=60.0, default_delay_seconds=0.0 if DEBUG else 1.0, max_depth=settings.GLOBAL_MAX_DEPTH, reuse_ttl_seconds=settings.PAGE_REUSE_TTL_SECONDS, discover_external=True, follow_nofollow=False, render_js=self.render_js, cache_assets=True)`.
  - `start(seeds=None, *, max_urls=None, run_in_background=True, render_js=False)` — resumes interrupted `in_progress` queue items to `pending`; uses `seeds or settings.GLOBAL_SEED_URLS`; normalizes seeds, registers each via `register_discovered_url(is_seed=True, recrawl=True)`, calls `_discover_seed_sitemaps(seed)`; if no normalized seeds/pending items, tries `_due_recrawls()` and may return `{"status": "idle", ...}`; if already running returns current status; resets counters, increments `run_id`, sets `started_at`; either creates background `asyncio.Task(_run_loop)` or awaits `_run_loop()`; returns `await self.status()`.
  - `stop()` — sets `stop_requested=True`; awaits running task if present; sets `running=False`.
  - `status()` — crawler metadata, user agent, counters, `queue_pending` count, `last_error`, and `index=await store.stats()`.
  - `queue(limit=100)` — serializes queue items (id, url, priority, depth, status, source_crawler) up to limit.
  - `stats()` — store stats plus run counters/run_id/running/crawler.
  - `_due_recrawls()` — scans all URL rows; skips fresh pages (using page `freshness_seconds` or `PAGE_REUSE_TTL_SECONDS` and `is_fresh`) and rows with status in `{None, queued, discovered, blocked_by_ssrf}`; registers due URLs with `recrawl=True`.
  - `_next_item()` — lists pending + retrying items, triggers `_due_recrawls()` when queue empty and `max_urls is None`; sorts by `(-priority or computed priority, created_at)` and returns first.
  - `_run_loop()` — creates one `SharedCrawlEngine` with `get_fetcher("global")` and policy; loops while not stopped and below `max_urls` (counted as successful crawls): pops item, sets queue item `in_progress`, calls `engine.crawl_url`, calls `index_outcome`; retryable outcomes with `retry_count < FAILED_URL_MAX_RETRIES` → queue status `retrying` and `retry_count+1`; successful → `done`; skipped → `skipped`; else `failed`. Updates run counters. On unexpected exception, records `last_error`, increments failures, sets item `pending` with incremented retry count while under cap else `failed`. `finally: running=False`.
  - `_resume_interrupted(store)` — resets `in_progress` to `pending`.
  - `_discover_seed_sitemaps(seed_url)` — checks `GLOBAL_QUEUE_LIMIT`; discovers sitemap page URLs through `discover_sitemap_page_urls` with robots callback; registers each (depth 1) via `register_discovered_url`, ensuring domain rows.
- **Module singleton:** `_crawler = GlobalCrawler()`, `get_global_crawler()`, `reset_global_crawler()`.
- **Failure impact:** Unexpected engine/store exceptions are caught per item to keep the loop alive; background task failures are otherwise logged only through `last_error`.

#### `backend/features/global_crawler/indexer.py` — Category: Global index writer

- **Functions:**
  - `register_discovered_url(store, url, *, depth, source_crawler, is_seed=False, queue_name="global", recrawl=False)` — upserts domain/website, loads existing URL, upserts URL (preserving existing crawl_status, minimum depth, seed flag), computes priority via `compute_priority`, enqueues into `crawl_queue`; returns enqueue result.
  - `index_outcome(store, outcome, *, depth)` — updates URL row (`crawl_status`, `last_http_status`, `last_crawled_at`, increments `error_count` for `failed` / `blocked_by_ssrf`), registers in-scope discovered URLs at `depth+1`, registers external URLs at depth 0 and records `discovered_from` on the external domain.
- **Callers:** `GlobalCrawler`.
- **Failure impact:** Persistence failures throw inside `_run_loop`, which retries the queue item.

#### `backend/features/global_crawler/priority.py` — Category: Priority scoring

- **Functions:** `_aware(value)` (attach UTC if naive); `compute_priority(*, url, depth=0, inlink_count=0, is_seed=False, last_crawled_at=None, error_count=0, now=None, changed_recently=False)` → rounded float:
  `100*is_seed + 40*is_homepage + 30/(1+depth) + 15*log2(1+inlink_count) + 25*min(staleness_ratio, 2) - 10*error_count`, where `staleness_ratio = hours_since_last_crawl / recrawl_interval_hours(...)` or 2.0 if never crawled.
- `priority_for_record(record, is_seed=False)` — convenience wrapper for dict rows.
- **Callers:** `indexer.register_discovered_url`, `GlobalCrawler._next_item`, tests.
- **Failure impact:** Pure function; affects crawl ordering only.

#### `backend/features/global_crawler/routes.py` — Category: API routes

- **Prefix:** `/api/crawler/global`.
- **Request model `GlobalStartRequest`:** `seeds: list[str] = []`, `max_urls: int | None` (`ge=1, le=10000`), `render_js: bool = False`.
- **Endpoints:** `GET /status`, `POST /start` (admin secret; calls `start(..., render_js=...)` with default background execution), `GET /queue` (`limit: int = 100`, returns `{"queue", "count"}`), `GET /stats`, `POST /stop` (admin secret). Detailed in Section 8.

### 2.6 `backend/features/site_audit/`

#### `backend/features/site_audit/crawler.py` — Category: Site Audit orchestration (implemented)

- **Constant:** `SOURCE = "SEOPlatformSiteAudit"`.
- **Class `SiteAuditCrawler`:**
  - State: `tasks: dict[crawl_id, asyncio.Task]`, `cancel_flags: dict[crawl_id, asyncio.Event]`.
  - `policy(*, host, max_urls, concurrency, urls_per_minute, max_depth=None, include_subdomains=False, render_js=False)` → `CrawlPolicy(name=SOURCE, user_agent=settings.site_audit_user_agent, robots_token="SEOPlatformSiteAudit", concurrency, urls_per_minute, default_delay_seconds=max(0, 60/urls_per_minute) or 2.0, max_urls, max_depth, reuse_ttl_seconds=settings.PAGE_REUSE_TTL_SECONDS, discover_external=False, stay_on_host=host, include_subdomains, follow_nofollow=False, render_js, cache_assets=True)`.
  - `start(*, project_id, start_url, max_urls=None, concurrency=None, urls_per_minute=None, max_depth=None, include_subdomains=False, render_js=False, run_in_background=True)` — normalizes start URL, raises `ValueError("A valid public http(s) project URL is required")` or missing-host error; creates `project_crawls` row with defaults `SITE_AUDIT_MAX_URLS`, `SITE_AUDIT_CONCURRENCY`, `SITE_AUDIT_URLS_PER_MINUTE`; creates cancel `Event`; either creates background task `run(crawl_id)` or awaits it; returns crawl record.
  - `cancel(crawl_id)` — sets cancel event if present; returns crawl unchanged if already `completed`/`failed`/`cancelled`; otherwise updates status to `cancelling`; returns None if crawl absent.
  - `run(crawl_id)` — loads crawl, builds policy and `SharedCrawlEngine` with `get_fetcher("audit")`; sets status `running` + `started_at`; defines `enqueue(url, depth=0)` (normalizes, dedups via `seen` set, host scope via `is_same_host`, depth check, `len(seen) >= max_urls` cap, appends to shared `queue`, persists `crawl_queue` row via `store.enqueue(queue_name="site_audit", priority=0, project_crawl_id=crawl_id)`); enqueues start URL depth 0; calls `_discover_sitemaps` to enqueue sitemap URLs depth 1; spawns `workers = max(1, concurrency)` worker coroutines sharing `queue`, `seen`, `crawled`, `in_flight`, and an `asyncio.Lock`:
    - each worker checks cancel flag, pops URL when `crawled < max_urls`, crawls via `engine.crawl_url(current, depth=depth, allow_reuse=True)`, saves audit result via `save_audit_result`, increments `crawled` only on `is_successful_crawl`, enqueues discovered URLs at `depth+1`, updates `project_crawls` progress (`urls_crawled`, `urls_discovered=len(seen)`) under lock.
    - After `asyncio.gather`: computes crawl-wide issues with `apply_crawl_wide_issues(list_audit_results(crawl_id))`, stores payloads back through `upsert_project_crawl_url`; if cancel flag set → status `cancelled` with `finished_at`; else → status `completed` with `finished_at`.
    - On exception → status `failed` with `error=str(exc)` and `finished_at`.
  - `_discover_sitemaps(engine, start_url, enqueue)` — `discover_sitemap_page_urls` with robots callback and host filter, enqueue each at depth 1.
- **Module singleton:** `_audit_crawler = SiteAuditCrawler()`, `get_site_audit_crawler()`, `reset_site_audit_crawler()`.
- **Failure impact:** Startup failures raise `ValueError` (route maps to 400); runtime failures set crawl `failed`.

#### `backend/features/site_audit/audit_results.py` — Category: Audit result building (implemented)

- **Functions:**
  - `issues_for_outcome(outcome)` → list of `{code, message}`:
    - `blocked_by_robots` if `outcome.robots_blocked`
    - `http_error` if `http_status >= 400`
    - `redirect` if `redirect_chain` non-empty
    - when parsed page exists: `missing_title` (no title), `missing_meta_description`, `missing_h1` (no `h1` headings), `image_missing_alt` per image with empty alt
  - `serialize_outcome(outcome)` → payload with `url`, `final_url`, `http_status`, `redirect_chain`, `canonical_url`, `title`, `meta_description`, `headings`, `images`, `internal_links` (URLs), `external_links`, `content_hash`, `reused`, `changed`, `rendered`, `status`, `error`, `issues`.
  - `apply_crawl_wide_issues(results)` — after crawl: computes duplicate non-empty titles (`duplicate_title`), duplicate meta descriptions (`duplicate_meta_description`), and broken internal links (`broken_internal_link` when target URL in result set has status >= 400); adds `broken_links` list and appends issues to payload copies; accepts rows either with `payload` or flat payload.
  - `save_audit_result(store, *, crawl_id, outcome)` — serializes outcome, upserts `project_crawl_urls` row (http_status, crawl_status, reused, payload) and inserts `audit_results` row (title, meta_description, canonical_url, payload).
- **Callers:** `SiteAuditCrawler.run`, `features/site_audit/routes.py` (`audit_results` re-applies crawl-wide issues in-memory when serving).
- **Failure impact:** Exceptions inside a worker mark crawl failed; issue payload is persisted JSON.

#### `backend/features/site_audit/routes.py` — Category: API routes (implemented)

- **Routers:**
  - `router = APIRouter(prefix="/api/v1/site-audit", tags=["Site Audit"])` — `GET /health` returns `{"feature": "site-audit", "status": "ok"}`.
  - `audit_router = APIRouter(prefix="/api/crawler/audit", tags=["Site Audit Crawler"])`.
- **Request model `AuditStartRequest`:** `project_id: str`, `url: str`, `max_urls: int | None` (1..10000), `concurrency: int | None` (1..10), `urls_per_minute: float | None` (1..600), `max_depth: int | None` (0..50), `include_subdomains: bool = False`, `render_js: bool = False`.
- **Helper `_owned_crawl(crawl_id, user)`** — loads crawl (404 if missing) and calls `require_project_owner(crawl["project_id"], user)`.
- **Endpoints:** `POST /start` (JWT + project owner; maps `ValueError` to 400; returns `crawl_id`, `status`, `start_url`), `GET /{crawl_id}/status` (JWT + owner; progress percent = `min(100, crawled/discovered*100)` when discovered > 0, 100 if completed and zero discovered), `GET /{crawl_id}/results` (JWT + owner; reapplies crawl-wide issues and returns count/results), `GET /project/{project_id}/history` (JWT + project owner), `POST /{crawl_id}/cancel` (JWT + owner). Detailed in Section 8.

#### `backend/features/site_audit/javascript_rendering.py` — Category: Helper (implemented, not wired to a route)

- **Function:** `javascript_rendering(url, user_agent)` — calls `get_renderer().render(url, user_agent=user_agent)` and returns `{url: result.requested_url, final_url, status_code, html: result.text, error}`. Exists as a reusable helper; no route imports it currently (rendering is triggered inside `SharedCrawlEngine` via policy/HTML heuristic).

#### Remaining `backend/features/site_audit/` placeholder files

Scaffold stubs (each defines `async def <name>(**kwargs)` raising `NotImplementedError`). None are referenced by the crawler routes: `audit_history.py`, `audit_reports.py`, `broken_links.py`, `images.py`, `indexability.py`, `internal_links.py`, `international_seo.py`, `llms_txt.py`, `mobile_seo.py`, `on_page_seo.py`, `page_inspect.py`, `performance.py`, `redirects.py`, `structured_data.py`, `technical_seo.py`.

### 2.7 Other backend feature packages (all scaffold placeholders)

Every file below exists and defines either a stub async function named after the file (raising `NotImplementedError`) or, for `routes.py`, a tiny `feature_health()` endpoint returning `{"feature": "<name>", "status": "ok"}`. None are registered in `main.py` and none interact with the crawler.

| Feature directory | Files |
| --- | --- |
| `backend/features/admin/` | `crawler_management.py`, `data_management.py`, `routes.py`, `storage_management.py`, `system_status.py`, `user_management.py` |
| `backend/features/ai_content/` | `content_grader.py`, `content_helper.py`, `content_optimizer.py`, `content_repurposing.py`, `routes.py`, `topic_coverage.py` |
| `backend/features/auth/` | `login.py`, `logout.py`, `profile.py`, `routes.py`, `signup.py` |
| `backend/features/backlinks/` | `anchors.py`, `authority_metrics.py`, `backlinks.py`, `broken_backlinks.py`, `linking_authors.py`, `link_history.py`, `new_lost_links.py`, `referring_domains.py`, `referring_ips.py`, `routes.py` |
| `backend/features/bot_analytics/` | `ai_bots.py`, `bot_activity.py`, `bot_detection.py`, `crawl_statistics.py`, `log_analyzer.py`, `routes.py`, `search_bots.py` |
| `backend/features/brand_radar/` | `ai_visibility.py`, `brand_mentions.py`, `citation_tracking.py`, `competitor_mentions.py`, `prompt_tracking.py`, `routes.py`, `visibility_history.py` |
| `backend/features/content_explorer/` | `author_research.py`, `content_inventory.py`, `content_performance.py`, `content_search.py`, `content_trends.py`, `popular_pages.py`, `routes.py`, `web_explorer.py` |
| `backend/features/content_gap/` | `competitor_comparison.py`, `keyword_opportunities.py`, `missing_keywords.py`, `routes.py`, `shared_keywords.py` |
| `backend/features/dashboards/` | `comparisons.py`, `overview.py`, `portfolios.py`, `routes.py`, `widgets.py` |
| `backend/modules/module_01_keyword_research/gsc_insights/` | `api.py`, `clicks.py`, `ctr.py`, `data_import.py`, `impressions.py`, `position.py`, `routes.py`, `schemas.py`, `service.py` |
| `backend/modules/module_01_keyword_research/keywords_explorer/` | `keyword_clustering.py`, `keyword_difficulty.py`, `keyword_history.py`, `keyword_lists.py`, `keyword_questions.py`, `keyword_search.py`, `keyword_strategy.py`, `keyword_suggestions.py`, `parent_topic.py`, `related_keywords.py`, `routes.py`, `search_intent.py`, `search_volume.py`, `serp_analysis.py` |
| `backend/features/link_intersect/` | `common_backlinks.py`, `link_opportunities.py`, `missing_backlinks.py`, `routes.py` |
| `backend/modules/module_01_keyword_research/map_rank_tracker/` | `api.py`, `business_listings.py`, `local_rankings.py`, `local_visibility.py`, `reviews.py`, `routes.py`, `schemas.py`, `service.py` |
| `backend/features/projects/` | `create_project.py`, `delete_project.py`, `project_list.py`, `routes.py`, `update_project.py` |
| `backend/modules/module_01_keyword_research/rank_tracker/` | `api.py`, `cannibalization.py`, `competitor_tracking.py`, `keyword_tracking.py`, `position_history.py`, `ranking_alerts.py`, `ranking_distribution.py`, `routes.py`, `serp_features.py`, `share_of_voice.py`, `visibility.py` |
| `backend/features/reports/` | `alerts.py`, `csv_export.py`, `data_import.py`, `pdf_export.py`, `report_builder.py`, `routes.py`, `scheduled_reports.py` |
| `backend/features/seo_tools/` | `authority_checker.py`, `backlink_checker.py`, `broken_link_checker.py`, `keyword_generator.py`, `routes.py`, `serp_checker.py`, `website_seo_checker.py` |
| `backend/features/site_explorer/` | `batch_analysis.py`, `calendar.py`, `domain_comparison.py`, `opportunities.py`, `organic_competitors.py`, `organic_keywords.py`, `organic_positions.py`, `overview.py`, `page_inspect.py`, `paid_keywords.py`, `paid_pages.py`, `routes.py`, `site_structure.py`, `top_pages.py` |
| `backend/features/social_media/` | `brand_kit.py`, `content_calendar.py`, `post_manager.py`, `post_scheduler.py`, `routes.py`, `social_analytics.py` |
| `backend/features/traffic_explorer/` | `channel_analysis.py`, `competitor_traffic.py`, `country_traffic.py`, `page_traffic.py`, `routes.py`, `traffic_history.py`, `traffic_overview.py` |
| `backend/modules/module_01_keyword_research/web_analytics/` | `api.py`, `events.py`, `funnels.py`, `landing_pages.py`, `page_views.py`, `referrers.py`, `routes.py`, `tracking.py`, `visitors.py` |

### 2.8 `database/` files

| Path | Purpose / status |
| --- | --- |
| `database/schema.sql` | Comment-only master guide describing that shared tables load first, then feature tables, and that files are applied manually (it mentions `scripts/apply_schema.py`, which does **not** exist in this repository). |
| `database/shared/crawler.sql` | **Implemented schema.** `pgcrypto` extension; tables `users`, `projects`, `domains`, `websites`, `urls`, `pages`, `links`, `crawl_queue`, `crawl_history`, `robots_cache`, `page_snapshots`, `asset_cache` with indexes/constraints. Detailed in Section 7. |
| `database/features/global_crawler.sql` | **Implemented schema, not wired to Python.** `global_crawler_runs` and `global_crawler_seeds`. |
| `database/features/site_audit.sql` | **Implemented schema.** `project_crawls`, `project_crawl_urls`, `audit_results` with indexes. |
| `database/migrations/001_crawler_system.sql` | psql meta-script using `\i` to include `database/shared/crawler.sql`, `database/features/global_crawler.sql`, `database/features/site_audit.sql` (relative to repo root invocation). |
| `database/migrations/002_crawler_finalize.sql` | Additive migration: adds `crawl_queue.retry_count` + `idx_crawl_queue_retry`; creates `asset_cache` + index; adds `project_crawls.max_depth`, `include_subdomains`, `render_js`. Safe to apply after 001 (uses `IF NOT EXISTS`). |
| `database/shared/crawl_history.sql`, `data_freshness.sql`, `data_sources.sql`, `domains.sql`, `keywords.sql`, `links.sql`, `pages.sql`, `projects.sql`, `urls.sql`, `users.sql`, `websites.sql`, `workspaces.sql` | Comment-only placeholders (`-- TODO: add CREATE TABLE statements...`). The tables for many of these names are actually created in `shared/crawler.sql`. |
| `database/features/admin.sql`, `ai_content.sql`, `backlinks.sql`, `bot_analytics.sql`, `brand_radar.sql`, `content_explorer.sql`, `gsc_insights.sql`, `keywords_explorer.sql`, `local_seo.sql`, `rank_tracker.sql`, `reports.sql`, `site_explorer.sql`, `social_media.sql`, `traffic_explorer.sql`, `web_analytics.sql` | Comment-only placeholders (`-- TODO: add tables for ...`). |
| `database/functions/.gitkeep`, `database/indexes/.gitkeep`, `database/migrations/.gitkeep`, `database/policies/.gitkeep` | Empty placeholder directories (no SQL objects). In particular, `database/policies/` has **no RLS policies**. |

### 2.9 `tests/` files

See Section 10 for coverage detail and latest run results.

| Path | Purpose |
| --- | --- |
| `tests/conftest.py` | Sets test env vars before imports (`USE_MEMORY_STORE=true`, `DEBUG=true`, `ENABLE_DEV_FIXTURES=true`, test JWT/admin secrets); autouse runtime reset; `Public resolver`; `DisabledRenderer`; fixtures `store`, `example_site`, `mapping_fetcher`, `seeded_project`, `auth_header`, `other_auth_header`, `client` (FastAPI `TestClient`). |
| `tests/test_crawler_regressions.py` | Regression tests: SSRF/robots/HTTP failures not counted as success; robots fetch states; malformed HTML robots; robots enforcement; counter resets; queue dedup/reschedule/concurrent enqueue; URL record merge; MemoryStore fields; admin-secret gating; placeholder JWT rejection; production store must not fall back to memory; dev fixture end-to-end. |
| `tests/test_fetcher.py` | HTML fetch + redirect follow, redirect to private IP rejected, executable content types rejected, redirect count limit. |
| `tests/test_robots.py` | Specific agent overrides wildcard, wildcard fallback, empty Disallow, missing robots allows / 5xx temporary. |
| `tests/test_scheduler.py` | Strictest interval selection; backoff multiplier growth on errors. |
| `tests/test_safety.py` | Public/private IP classification; blocked hostnames; private literal/localhost rejection; private DNS answers rejected; public answers accepted. |
| `tests/test_dns_pinning.py` | IPv6 classification; mixed DNS answers rejected; connection pinned to validated public IP; DNS rebinding blocked at connect; literal private IP blocked. |
| `tests/test_parser.py` | Metadata/links/images extraction; nofollow skip and external split; stylesheets/scripts; sitemap and sitemap index parsing. |
| `tests/test_renderer.py` | JS shell detection; private navigation blocked; fake renderer; Playwright JS execution test (requires installed Chromium — currently failing in this environment); private subresource rejected. |
| `tests/test_assets.py` | Asset content-type allow list rejects executables; cache validators + conditional headers. |
| `tests/test_cancellation.py` | Site Audit cancellation; global crawler resumes `in_progress` queue items. |
| `tests/test_url_normalizer.py` | Relative resolution/fragment stripping; query sort/tracking removal; rejects non-http and credentials; rejects non-standard ports; fingerprint consistency; homepage/host helpers. |
| `tests/test_data_reuse.py` | Content hash change detection; fresh pages reusable; error pages not reused; recrawl intervals for important pages. |
| `tests/test_global_crawler.py` | Priority ordering; global crawl discovers links and external domains; fresh page reuse; global endpoints. |
| `tests/test_site_audit.py` | Site Audit scope + stored page data; reuse shared public data; audit endpoints auth/ownership and status/results/cancel. |
| `tests/test_postgres_integration.py` | Real PostgreSQL tests marked skip unless `DATABASE_URL`/`SUPABASE_URL` point at the specific configured Supabase project ref; verifies project ref, sync ping/transaction, PostgresStore URL fields, queue dedup/recrawl, persistence across store instances, crawler tables exist. |
| `tests/test_auth.py`, `tests/test_projects.py`, `tests/test_database.py`, `tests/test_crawler.py` | Placeholder tests marked `pytest.mark.skip(reason="... tests are not implemented yet")`. |
| `tests/features/.gitkeep` | Empty placeholder directory. |

### 2.10 `docs/` files

| Path | Status / purpose |
| --- | --- |
| `docs/PROJECT_OVERVIEW.md` | Existing scaffold overview of the Ahrefs-style platform and architecture. |
| `docs/FOLDER_STRUCTURE.md` | Existing scaffold folder-structure description. |
| `docs/DATABASE_DESIGN.md` | Existing scaffold database design notes. |
| `docs/DATA_SHARING.md` | Existing scaffold data-sharing notes. |
| `docs/API_DOCUMENTATION.md` | Existing scaffold API notes (health endpoints and crawler paths). |
| `docs/SETUP_GUIDE.md` | Existing scaffold setup guide. |
| `docs/CRAWLER_TECHNICAL_DOCUMENTATION.md` | This document. |

---

## 3. Technology and Library Explanation

### 3.1 Language and runtime

- **Python 3.12** (per the local `.venv` and the type syntax used: `list[str]`, `X | None`, `from __future__ import annotations`). The project source does not declare a Python version file; the environment's virtualenv is used for tests.
- **Asynchronous I/O model:** `asyncio` event loop for crawling, HTTP, scheduling locks, cancellation events, background tasks (`asyncio.create_task`), and worker coordination.
- **No ORM, no migration framework, no task queue broker, no external cache service, no Docker configuration** are present in the repository.

### 3.2 Third-party dependencies actually present in `backend/requirements.txt`

| Requirement | Status | Where it is actually used | Technical reason visible in code |
| --- | --- | --- | --- |
| `fastapi` | **Used** | `main.py`, feature route modules, `security/admin.py`, `security/authentication.py`, `dev_fixtures` route | Defines the REST API, dependency injection (`Depends`), Pydantic request bodies, HTTPException responses, `APIRouter` prefixes/tags, lifespan startup. |
| `uvicorn[standard]` | **Runtime server, not imported** | Not imported in Python code; the FastAPI `app` is designed to be served by an ASGI server such as uvicorn (README/setup docs). | Standard ASGI server paired with FastAPI. Test coverage uses `fastapi.testclient.TestClient` instead. |
| `pydantic` | **Used** | `GlobalStartRequest` (`features/global_crawler/routes.py`), `AuditStartRequest` (`features/site_audit/routes.py`) | Request body validation with `BaseModel` and `Field` constraints (`ge`/`le` bounds). |
| `python-dotenv` | **Used** | `config.py`: `load_dotenv(Path(__file__).with_name(".env"))` | Loads `backend/.env` before `Settings` reads `os.getenv`. |
| `python-multipart` | **Not used** | No imports in any backend Python file; no form/file upload routes exist. | — |
| `supabase` | **Not used** | No Python import anywhere in `backend/`; database access is direct `psycopg` with `DATABASE_URL`. | — |
| `psycopg[binary]` | **Used** | `shared/crawler/store.py` (`PostgresStore`), `shared/database/connection.py` | psycopg 3 PostgreSQL driver; connections use `dict_row`; all calls are synchronous and executed via `asyncio.to_thread`. |
| `httpx` | **Used** | `fetcher.py`, `pinned_transport.py` | Async HTTP client with custom transport, streaming response iteration, explicit timeouts, redirects disabled for manual handling, `trust_env=False` to avoid environment proxies. |
| `httpcore` | **Used** | `pinned_transport.py` (`httpcore.AsyncNetworkBackend`, `AutoBackend`) | Custom network backend to pin TCP connects to a validated public IP. Uses private/internal attribute `_pool._network_backend` and `httpcore._backends.auto.AutoBackend`. |
| `beautifulsoup4` | **Used** | `parser.py` (`BeautifulSoup(html, "lxml")`) | Tolerant HTML parsing for metadata, headings, links, images, scripts, stylesheets. |
| `lxml` | **Used indirectly** | Passed as the BeautifulSoup parser name `"lxml"`; never imported directly. | Fast, tolerant XML/HTML parser backend. |
| `playwright` | **Used lazily** | `renderer.py` imports `playwright.async_api.async_playwright` inside `PageRenderer.start()`; `tests/test_renderer.py` imports it for the real-browser test. | Headless Chromium rendering for JavaScript-heavy pages, with route interception for SSRF guards. If the package/browser is missing, `PageRenderer` reports errors rather than crashing app import. |
| `python-jose[cryptography]` | **Used** | `shared/security/authentication.py` (`jose.jwt`, `JWTError`) | HS256 JWT access tokens for site-audit endpoints. |
| `passlib[bcrypt]` | **Not used** | No imports found. | — |
| `pytest` | **Dev/test** | `pytest.ini`, `tests/` | Test runner. |
| `pytest-asyncio` | **Dev/test** | `pytest.ini` (`asyncio_mode = auto`), async tests | Async test support without per-test decorators in auto mode (some tests still use `@pytest.mark.asyncio`). |

### 3.3 Python standard library usage (no hidden dependency)

| Module | Used for |
| --- | --- |
| `asyncio` | Tasks, locks, events, semaphores, `to_thread`, sleep, gather |
| `dataclasses` | `FetchResult`, `ParsedPage`, `CrawlPolicy`, `CrawlOutcome`, `Settings`, `DomainState`, `Robots*` |
| `datetime`, `timezone`, `timedelta` | UTC timestamps, freshness/recrawl calculations, cache expiry |
| `hashlib` | SHA-256 content hashes and URL fingerprints / duplicate keys |
| `hmac` | Constant-time admin secret comparison |
| `ipaddress`, `socket` | SSRF public-IP classification and DNS resolution |
| `ssl` | Type/default argument in `build_pinned_transport(verify=True)` |
| `json` | JSONB serialization for headings/images/redirect chains/payloads |
| `re` | URL percent-encoding normalization and robots rule pattern compilation |
| `gzip` + `xml.etree.ElementTree` | Sitemap decompression/parsing |
| `urllib.parse` | URL parsing/joining/quoting/encoding (no `urllib.robotparser`) |
| `uuid` | IDs for memory-store records and dev fixtures |
| `email.utils.parsedate_to_datetime` | HTTP date parsing helper in `assets.py` |
| `collections` (`defaultdict`), `typing`, `pathlib`, `os`, `logging`, `time`, `math`, `contextlib` | General support |

### 3.4 What is intentionally custom rather than a third-party library

These choices are visible in the code (the repository has no ADR explaining why, so the rationale column is inferred from implementation):

| Concern | Custom implementation | Inferred reason / trade-off |
| --- | --- | --- |
| robots.txt parsing | `robots.py` (`parse_robots_txt`, `policy_for_status`, `RobotsClient`, `RobotsCache`) | Full control over user-agent group merging, longest-match Allow/Disallow, wildcard `*`/`$`, Crawl-delay, explicit 4xx/5xx/HTML-invalid handling, and fallback states. Trade-off: more code to maintain than a library. |
| Redirect + retry + streaming limits | `HttpFetcher._fetch_with_redirects`, `_request_with_retries`, `_stream_once` | Needed step-by-step SSRF revalidation for each redirect hop, per-purpose content-type checks, byte truncation, and Retry-After handling in one place. |
| DNS pinning | `pinned_transport.py` | Standard `httpx` resolves again at connect time; custom httpcore backend binds TCP connect to the validated public IP. Uses private httpcore/httpx internals, so it is version-sensitive. |
| XML sitemap parsing | `url_discovery.parse_sitemap` | Small scope (urlset + sitemapindex + gzip); avoids a dependency; namespaces handled by stripping `{...}`. |
| Priority scoring | `priority.compute_priority` | Simple deterministic formula for seeds/homepage/depth/inlinks/staleness/errors. |
| Per-domain scheduling | `scheduler.DomainScheduler` | Per-domain locks + `next_allowed_at` + adaptive multiplier. |
| In-memory AssetCache | `assets.AssetCache` | Conditional requests (`ETag`/`Last-Modified`) + `Cache-Control` TTL without external cache infrastructure. |
| JWT auth | `authentication.py` via `python-jose`; `HTTPBearer` | Minimal bearer-token gate for project-scoped routes; no Supabase Auth integration exists yet. |

### 3.5 Database access pattern note

`PostgresStore` and `shared/database/connection.py` both open a **new synchronous psycopg connection per operation** and run it through `asyncio.to_thread`. The comment in `connection.py` states: *"Windows default event loops cannot run psycopg in async mode, so this module uses synchronous connections and lets callers execute them in a worker thread."* Consequences visible in code:

- No connection pooling is configured.
- Each call commits and closes its connection via context managers (`with self._connect() as conn` / `with conn.cursor()`).
- Multi-statement atomicity across separate store method calls is not guaranteed (each method is its own transaction).
- Tests that exercise real PostgreSQL are skipped unless configured credentials point to the expected Supabase project.

---

## 4. Alternative Technology Comparison

**How to read this section:** The "Current choice" column is confirmed from code. The "Alternatives" column lists technologies that are *not present* in this repository. Statements about why an alternative may or may not fit are technical analysis/recommendations, **not evidence that the team evaluated and rejected them**. No benchmark or performance numbers are invented.

### 4.1 HTTP client and transport

| Current choice (confirmed) | Alternatives (not in repo) | Comparison / considerations | Recommendation |
| --- | --- | --- | --- |
| `httpx.AsyncClient` with custom `SafeTransport` + custom `httpcore` pinned backend; manual redirects; streaming byte caps; `trust_env=False` | `aiohttp`, `requests` (sync, thread-offloaded), `urllib.request` | `httpx` provides async + transport abstraction that makes IP pinning and pre/post validation possible. `aiohttp` is also async but would require re-implementing transport-level pinning differently. `requests` is sync and would need thread pools. | Keep `httpx`; track httpx/httpcore versions because pinning depends on internal `_pool._network_backend`. |
| IP-pinned httpcore backend | Application-layer pre-check only; egress proxy with DNS filtering; OS-level firewall | Pinning closes the DNS-rebinding window between validation and connect; egress proxy enforcement is defense-in-depth at infrastructure level. | Keep pinning + add network egress egress policy/proxy as defense-in-depth (future). |

### 4.2 HTML parsing and extraction

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| BeautifulSoup 4 + `lxml` parser (`parse_html`, `extract_metadata`) | `selectolax`, `lxml.html` directly, `parsel` | BeautifulSoup is easy to read and tolerant; `lxml` backend is fast enough for metadata extraction. No measured benchmark exists in repo. | Keep; if large-scale throughput becomes a bottleneck, benchmark `selectolax`/`lxml` before switching. |

### 4.3 JavaScript rendering

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| Optional Playwright Chromium (`PageRenderer`) with per-request route guard and concurrency semaphore | Selenium/WebDriver, Puppeteer (Node), rendering service, headless Chrome via CDP directly | Playwright integrates cleanly with asyncio and request interception (used for SSRF checks on subresources). Adds heavy browser binary requirement. | Keep optional; document `playwright install` for environments that enable rendering. |

### 4.4 Database driver and persistence

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| psycopg 3 synchronous connections + `asyncio.to_thread`; hand-written SQL upserts; manual SQL files | SQLAlchemy/asyncpg ORM stack; Supabase client library; Alembic migrations; connection pool (`psycopg_pool`) | Direct SQL keeps schema visible and avoids ORM overhead, but means no pooling and no migration tracking. `supabase` package is listed in requirements but unused. | Add `psycopg_pool` or async driver planned for target environment; adopt a migration tool (Alembic or plain versioned SQL runner) if deploys become frequent. |
| `CrawlStore` Protocol with `MemoryStore` and `PostgresStore` implementations | Single Postgres-only implementation; SQLite for local dev | Protocol enables fast deterministic tests without a database and explicit dev mode; caveat: behavioural differences exist (e.g., memory store has no SQL constraints) and `reset_runtime()` wipes memory state. | Keep; expand parity tests between MemoryStore and PostgresStore. |

### 4.5 robots.txt, sitemaps, URL utilities

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| Custom robots parser/evaluator/cache in `robots.py` | `urllib.robotparser`, `reppy`, `protego` (Scrapy) | Custom code supports explicit fetch-state semantics, user-agent token grouping, wildcard `*`/`$`, `Crawl-delay`; third-party parsers may be better tested/compliant. | Keep custom for now; consider `protego` only if robots compliance gaps are found; add conformance tests. |
| Custom XML sitemap parsing via `ElementTree` | `ultimate-sitemap-parser`, `uservalidate`, `lxml` | Small, dependency-free implementation handles urlset/index/gzip; no support for alternate formats (RSS/Atom, plain text sitemaps). | Keep; add support only if needed. |
| Pydantic models only for API request bodies; dataclasses internally | Full Pydantic models everywhere | Dataclasses are lightweight and internal; Pydantic validates external inputs. | Keep. |
| JWT via `python-jose` + `HTTPBearer` | Supabase Auth verification, `pyjwt`, OAuth provider | Current setup has no login/signup endpoints; dev fixture issues tokens via `JWT_SECRET`. Supabase keys are loaded but unused. | Replace with real identity provider integration when auth is implemented (future). |
| Admin control via shared header secret (`X-Crawler-Admin-Secret`) | JWT role claim (admin role), signed admin session, network allowlist | Shared secret is a temporary gate explicitly labelled so in code. | Move global crawler control behind authenticated admin role before exposing publicly. |

### 4.6 Queueing, scheduling, and job execution

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| `crawl_queue` table + in-process asyncio loop / tasks; `DomainScheduler` locks; `GLOBAL_QUEUE_LIMIT` cap check | Celery/RQ/Arq workers with Redis; Kafka/SQS; dedicated crawl scheduler service | In-process execution is simple and testable but tied to one process; background tasks do not survive restart (queue rows do, and global crawler resets `in_progress` to `pending` on next start; site audit crawls stuck `running` are not auto-resumed). No distributed rate limiting. | Add external worker/queue when scaling horizontally; persist per-domain rate state in Redis/DB for multi-worker setups. |

### 4.7 Caching and deduplication

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| In-memory `AssetCache`, in-memory `RobotsCache`; DB tables `asset_cache` and `robots_cache` exist but are not wired; dedup via `urls.normalized_url` unique, queue unique index, in-memory `seen` sets, SHA-256 content hash | Redis cache; DB-backed robots/asset cache; Bloom filters for URL dedup | In-memory caches vanish on restart and are per-process; DB tables are ready but store methods for assets are absent; robots store methods exist but unused. | Wire `AssetCache` and `RobotsCache` to existing DB tables or Redis (future). |

### 4.8 Testing

| Current choice (confirmed) | Alternatives | Comparison | Recommendation |
| --- | --- | --- | --- |
| pytest + pytest-asyncio; `MemoryStore`; `MappingFetcher`; `FakeRenderer`; disabled real Playwright browser except one test; optional Postgres integration tests gated by env | `unittest`, `tox`, coverage tooling, VCR/HTTP cassettes | Deterministic in-process fakes make tests fast and offline; real Playwright test requires browser download; no coverage measurement config exists. | Add coverage reporting and mark the Playwright browser test as explicitly optional/skipped when binaries are absent. |

---

## 5. Step-by-Step Workflows

All function names below match the current source.

### 5.1 Application startup and configuration

1. `backend/config.py` is imported: `load_dotenv(Path(__file__).with_name(".env"))` loads `backend/.env`, then `settings = Settings()` reads env values into the dataclass.
2. `backend/main.py` creates `FastAPI(..., lifespan=lifespan)` and adds CORS middleware from `settings.CORS_ORIGINS`.
3. `register_routers()` imports and mounts:
   - `features.global_crawler.routes.router` (`/api/crawler/global`)
   - `features.site_audit.routes.audit_router` (`/api/crawler/audit`)
   - `features.site_audit.routes.router` (`/api/v1/site-audit`)
   - Optionally `/api/dev/fixtures` when `DEBUG` and `ENABLE_DEV_FIXTURES` are both truthy.
4. On ASGI startup, `lifespan` runs `validate_runtime_settings()`:
   - `DEBUG=true` → returns without checks.
   - `DEBUG=false` and placeholder `JWT_SECRET` → raises `RuntimeError`, app does not start.
5. `await init_store()`:
   - `USE_MEMORY_STORE` truthy → creates `MemoryStore` and sets it as global store.
   - Otherwise requires `DATABASE_URL`, constructs `PostgresStore`, calls `tables_ready()` (checks `urls` table exists). Failure raises `StoreInitError`; **no fallback to memory**.
6. Requests are served. The `TestClient` context manager in tests runs the same lifespan.

### 5.2 Global Web Crawler workflow (`SEOPlatformBot`)

**Trigger:** `POST /api/crawler/global/start` with header `X-Crawler-Admin-Secret`, body `{"seeds": [...], "max_urls": N, "render_js": bool}`; or programmatic `get_global_crawler().start(...)`. If `seeds` is omitted/empty, `settings.GLOBAL_SEED_URLS` is used.

1. **Auth gate:** `require_crawler_admin` checks configured `CRAWLER_ADMIN_SECRET` (503 if unset) and compares header with `hmac.compare_digest` (401 on mismatch).
2. **Route handler:** `global_start` calls `get_global_crawler().start(payload.seeds or None, max_urls=payload.max_urls, render_js=payload.render_js)`. Background execution is the default (`run_in_background=True`).
3. **Resume interrupted items:** `GlobalCrawler.start` calls `_resume_interrupted(store)` → every `crawl_queue` row with `queue_name="global"` and `status="in_progress"` becomes `pending`.
4. **Seed registration:** For each seed:
   - `normalize_url(seed)`; invalid/unsupported URLs are skipped.
   - `register_discovered_url(store, normalized, depth=0, source_crawler="SEOPlatformBot", is_seed=True)`:
     - upserts domain (`upsert_domain`) and website origin (`upsert_website`);
     - upserts the `urls` row, preserving prior crawl status/depth/seed flag semantics via `merge_url_record` / SQL `ON CONFLICT`;
     - computes priority with `compute_priority` (seed gets +100);
     - `store.enqueue(queue_name="global", normalized_url, priority, depth=0, source_crawler, project_crawl_id=None, is_seed=True, recrawl=True)` — inserting `pending` or, if previously `done`/`failed`/`skipped`, resetting to `pending` with `retry_count=0` (memory) / 0 (Postgres).
   - `_discover_seed_sitemaps(normalized)`:
     - aborts if pending queue length ≥ `GLOBAL_QUEUE_LIMIT`;
     - uses `discover_sitemap_page_urls(fetcher="global", seed_url, robots_allowed=robots.allowed, host=None)` (note `host=None` allows sitemap pages on other hosts);
     - for each page URL, stops when pending queue reaches `GLOBAL_QUEUE_LIMIT`, upserts its hostname as domain, and calls `register_discovered_url(..., depth=1, source_crawler="SEOPlatformBot")`.
5. **Empty check / recrawl:** If no normalized seeds and no pending/retrying queue items exist, `_due_recrawls()` scans stored URLs; if none are due, returns `{"status": "idle", "message": "No seed URLs or due recrawls were available.", "seeds": []}`. If due recrawls are found, they were enqueued and the run proceeds.
6. **Run state:** `max_urls` saved; `stop_requested=False`; `last_error=None`. If already `running`, returns `await self.status()` without starting a second loop. Otherwise resets run counters, increments `run_id`, sets `started_at`, `running=True`.
7. **Execution:**
   - `run_in_background=True` → `self.task = asyncio.create_task(self._run_loop())`, returns status immediately.
   - `run_in_background=False` (tests/manual) → awaits `_run_loop()`, then returns status.
8. **`_run_loop` iteration:**
   1. Stop if `stop_requested`; stop if `max_urls is not None and urls_crawled >= max_urls`.
   2. `_next_item()`:
      - loads `pending` + `retrying` queue items for `global`;
      - if empty and `max_urls is None`, calls `_due_recrawls()` and reloads;
      - sorts by `(-priority or computed priority, created_at)` and returns the head;
      - returns `None` if still empty.
   3. If `item is None`:
      - if `max_urls is not None` or no background `task` → break (run ends);
      - otherwise continuous mode → `await asyncio.sleep(5)` and poll again.
   4. Marks item `in_progress` (`update_queue_item`).
   5. Calls `engine.crawl_url(item["normalized_url"], depth=item.depth)` with the single shared `SharedCrawlEngine` created at loop start (`get_fetcher("global")`, policy with `discover_external=True`, `stay_on_host=None`).
   6. `index_outcome(store, outcome, depth)`:
      - updates the URL row status/status code/last crawled/error count;
      - calls `register_discovered_url` for each in-scope discovered URL (depth + 1) and for each external URL (depth 0, plus `upsert_domain(..., discovered_from=...)`).
   7. Queue item status:
      - outcome retryable (`failed`, `robots_unavailable`, `retrying`) and `retry_count < FAILED_URL_MAX_RETRIES` → `retrying`, `retry_count + 1`;
      - outcome `fetched_successfully` → `done`;
      - outcome `skipped` → `skipped`;
      - otherwise → `failed`.
   8. Run counters: success increments `urls_crawled`; `blocked_by_ssrf`/`blocked_by_robots` increment both `urls_blocked` and `urls_failed`; `skipped` increments `urls_skipped`; everything else increments `urls_failed`.
   9. If an exception escapes step 5–6: store `last_error`, increment `urls_failed`; if `retry_count < FAILED_URL_MAX_RETRIES`, set item back to `pending` with `retry_count + 1`, else `failed`. The loop continues.
9. **Termination:** `finally: self.running = False`. `stop()` sets `stop_requested=True`, awaits the background task if present, and sets `running=False`.
10. **Observability:** `GET /status` returns run state/counters plus queue pending count and store stats; `GET /queue` returns queue rows; `GET /stats` merges store counts with run counters.

**Note:** Although `policy.concurrency = GLOBAL_CONCURRENCY` and `urls_per_minute=60.0` are configured, `_run_loop` awaits `crawl_url` sequentially per item; `GLOBAL_CONCURRENCY` is not used to spawn parallel workers in the global crawler. Per-domain scheduling still applies inside `SharedCrawlEngine`.

### 5.3 Single URL through `SharedCrawlEngine.crawl_url`

This is the core flow shared by both crawlers. Inputs: `url`, `depth=0`, `allow_reuse=True`.

1. **Normalize:** `normalize_url(url)`. If `None` → `CrawlOutcome(status="skipped", error="invalid_url")`; `_record_history`; return.
2. **Depth guard:** If `policy.max_depth is not None and depth > max_depth` → `skipped`, `error="max_depth"`; history; return.
3. **Scope guard:** `scope_allows(normalized)`:
   - If `policy.stay_on_host` is unset (global crawler) → allowed.
   - Else `in_scope(normalized, stay_on_host, include_subdomains)`; failure → `skipped`, `error="out_of_scope"`; history; return.
4. **SSRF validation:** `validate_public_target(normalized, resolver=get_resolver())` → on `TargetBlockedError`: `blocked_by_ssrf`; history; return.
5. **robots.txt evaluation:** `robots.allowed(normalized)` → `(allowed, robots_policy)`:
   - `robots_policy.temporarily_unavailable()` (5xx, timeout, invalid HTML, fetch error) → `status="robots_unavailable"` (retryable), `error` from policy; history; return.
   - `not allowed` → `status="blocked_by_robots"`, `robots_blocked=True`, `error="robots_disallow"`; history; return.
   - Note: robots.txt fetch happens before the domain scheduler acquire in this method; `RobotsClient` has its own in-memory cache per engine/run.
6. **Fresh page reuse check:** `existing_page = store.get_page_by_url(normalized)`. If `allow_reuse and should_reuse_page(existing_page, policy.reuse_ttl_seconds)`:
   - re-parse stored HTML (`parse_html(html, normalized)`) if present;
   - rediscover links/external links via `discover_from_page` (applying scope callback if `stay_on_host` set, honoring `follow_nofollow`);
   - return `CrawlOutcome(status="fetched_successfully", reused=True, http_status=stored, final_url=stored final_url, content_hash=stored hash, parsed, discovered_urls, external_urls=external if discover_external else [])`; record history; **no network request**.
7. **Politeness acquire:** `crawl_delay = robots_policy.crawl_delay()`; `await scheduler.acquire(host, crawl_delay)` waits for per-domain lock and `next_allowed_at`.
8. **Fetch:** `await fetcher.fetch(normalized, purpose="page")` inside try/except; `finally` releases scheduler with response status code and numeric `Retry-After` (if header parses as float). If `fetch` returned `None` (exception), return `status="failed"`, `error=fetch_error or "fetch_failed"`; history; return.
9. **Blocked fetch result:** If `fetch_result.blocked_reason` is set:
   - `"ssrf_blocked"` → `status="blocked_by_ssrf"`;
   - any other blocked reason (`invalid_url`, `unsupported_content_type`, `redirect_loop`, `invalid_redirect`, `too_many_redirects`, etc.) → `status="skipped"`;
   - populate http status/final URL/redirect chain/error; history; return (not persisted as page).
10. **Optional rendering:** `should_render = policy.render_js or (html and html_needs_render(html))`. If true and `status_code < 400`:
    - `renderer = self.renderer or get_renderer()`;
    - `render_result = await renderer.render(final_url or normalized, user_agent=policy.user_agent)`;
    - if `render_result.ok and render_result.content`: replace `fetch_result` with render result, `html = render_result.text`, `rendered=True`.
11. **Parse:** `page_hash = content_hash(html=utf-8 bytes)` (fallback to `content_hash(content)` if no html); `previous_hash = existing_page.content_hash` if any.
    If `html` non-empty and status code `< 400` and content type contains `"html"` or trimmed HTML starts with `<`:
    - `parsed = parse_html(html, final_url or normalized)`;
    - `discovered, external = discover_from_page(parsed, scope, follow_nofollow)`;
    - if `policy.cache_assets`: `await _cache_page_assets(parsed)` (robots-checked fetch of up to `max_asset_fetches` stylesheets/scripts/images; exceptions ignored).
12. **Change detection and status:** `changed = detect_content_change(previous_hash, page_hash)`; initial status `fetched_successfully`; if `fetch_result.error` → `failed`; elif `status_code >= 400` → `failed`.
13. **Build outcome:** `CrawlOutcome(...)` with status, http status, final URL, redirect chain, parsed, hash, reused=False, changed, error, discovered/external, rendered.
14. **Persist:** `_persist_page(outcome, html, host, depth)`; then `_record_history(outcome)`; return outcome.

### 5.4 Outcome persistence (`_persist_page` and global indexing)

Inside `SharedCrawlEngine._persist_page`:

1. `origin_of(normalized_url)` → `store.upsert_website(origin, hostname=host)`.
2. `store.upsert_domain(host, last_crawled_at=now)`.
3. `store.upsert_url(normalized_url, hostname, scheme, source_crawler=policy.name, crawl_status=outcome.status, depth, last_crawled_at, last_http_status)` → returns `url_row` with `id`.
4. `previous = store.latest_snapshot(url_row["id"])`.
5. Build `page_fields` (http_status, final_url, content_hash, html, last_crawled_at, source_crawler, redirect_chain; plus `last_successful_crawl_at` only on success).
6. If `outcome.parsed`:
   - add canonical/title/meta description/headings/images/robots_meta to page fields;
   - for each parsed link: `upsert_url(link.url, ..., crawl_status="discovered")` and `upsert_link(normalized_url, link.url, anchor_text, rel, nofollow, is_internal, source_crawler)` (Postgres increments target `inlink_count` on first insert).
7. Read URL row's `inlink_count` → `recrawl_interval_hours(is_homepage(normalized), inlink_count, changed_recently=outcome.changed)`.
8. Set `page_fields["freshness_seconds"] = interval*3600`, `next_crawl_at = now + interval hours`.
9. `store.upsert_page(url_row["id"], **page_fields)` (JSON-encodes headings/images/redirect_chain in Postgres).
10. `store.upsert_url(normalized_url, next_crawl_at=..., crawl_status=outcome.status)`.
11. If `content_hash` present and (`previous is None` or hash differs from latest snapshot): `store.add_snapshot(url_id, content_hash, http_status, title, source_crawler)`.

After `crawl_url` returns to the global crawler, `index_outcome` adds discovery: increments URL `error_count` for failures/SSRF blocks, enqueues discovered/external URLs via `register_discovered_url` with recalculated priority.

Site Audit instead calls `save_audit_result(store, crawl_id, outcome)` which:
- `serialize_outcome(outcome)` (includes issue list from `issues_for_outcome`);
- `store.upsert_project_crawl_url(crawl_id, normalized_url, http_status, crawl_status, reused, payload)`;
- `store.add_audit_result(project_crawl_id, normalized_url, http_status, title, meta_description, canonical_url, payload)`.
Global pages are also stored in shared `urls`/`pages` by the shared engine regardless of crawler, which is why Site Audit can reuse them.

### 5.5 Sitemap and robots discovery workflow

`discover_sitemap_page_urls(fetcher, start_url, robots_allowed, host)`:

1. Compute `origin = origin_of(start_url)`; return `[]` if none.
2. Fetch `{origin}/robots.txt` with `purpose="robots"`.
3. If response ok and status `< 400`: `sitemap_urls_from_robots(text, origin)` parses `Sitemap:` lines (normalized against origin) and always appends default `/sitemap.xml`; else add default `/sitemap.xml`.
4. Deduplicate candidates via `unique_normalized`.
5. Process candidate list as FIFO queue (`pending.pop(0)`):
   - skip already processed sitemap URLs (`seen_sitemaps`);
   - if `host` filter supplied and sitemap host differs → skip (Site Audit passes the start host; Global seed discovery passes `host=None`);
   - if `robots_allowed` callback supplied and disallows the sitemap URL → skip;
   - `fetcher.fetch(sitemap_url, purpose="sitemap")`; skip if no content or status ≥ 400;
   - `parse_sitemap(result.content, result.content_type)` → `(page_urls, nested_sitemap_urls)`; gzip decompressed when magic bytes `\x1f\x8b` or content-type contains gzip; XML parse errors return empty lists; `sitemapindex` yields nested sitemap URLs only; `urlset` yields `<loc>` page URLs;
   - nested sitemap URLs appended to pending if unseen;
   - page URLs filtered by `host` if supplied and added once.
6. Return ordered page URLs.

In the global crawler, seed sitemap pages are registered at depth 1 with robots allowed check per sitemap URL, and the pending queue is capped at `GLOBAL_QUEUE_LIMIT`. In Site Audit, sitemap pages are passed to `enqueue(page_url, 1)` so scope, seen dedup, `max_urls`, and `max_depth` still apply.

### 5.6 Site Audit workflow (`SEOPlatformSiteAudit`)

**Trigger:** `POST /api/crawler/audit/start` with `Authorization: Bearer <JWT>`; body `AuditStartRequest`.

1. **JWT authentication:** `get_current_user` via `HTTPBearer(auto_error=False)`:
   - missing/non-bearer credentials → 401;
   - invalid/expired JWT or missing `sub` → 401;
   - user not found in store → 401.
2. **Ownership pre-check:** `require_project_owner(payload.project_id, user)`:
   - project missing → 404;
   - `project.owner_id != user.id` → 403.
3. **Start crawl:** `SiteAuditCrawler.start(project_id, start_url=payload.url, max_urls, concurrency, urls_per_minute, max_depth, include_subdomains, render_js)`:
   - `normalize_url(start_url)`; falsy → `ValueError` (route converts to HTTP 400);
   - `hostname_of(normalized)` missing → `ValueError`;
   - `store.create_project_crawl(project_id, start_url=normalized, status="queued", max_urls=max_urls or settings.SITE_AUDIT_MAX_URLS, concurrency=concurrency or settings.SITE_AUDIT_CONCURRENCY, urls_per_minute=urls_per_minute or settings.SITE_AUDIT_URLS_PER_MINUTE, max_depth=max_depth, include_subdomains, render_js)` → returns crawl record with `id`;
   - creates `cancel_flags[crawl_id] = asyncio.Event()`;
   - default `run_in_background=True`: creates task `self.run(crawl_id)` and returns crawl row (`status="queued"`); route responds `{crawl_id, status, start_url}`. With `run_in_background=False` (tests) it awaits completion and returns refreshed crawl row.
4. **`run(crawl_id)`:**
   - loads crawl; builds policy via `policy(...)` (host from start URL, `discover_external=False`, `stay_on_host=host`);
   - creates `SharedCrawlEngine(store=store, fetcher=get_fetcher("audit"), policy=policy)`;
   - updates `project_crawls`: `status="running"`, `started_at=now`.
   - **Local queue** `queue: list[(url, depth)]`, `seen: set[str]`.
   - **`enqueue(url, depth=0)`:** normalize; ignore invalid/seen; `is_same_host(normalized, host, include_subdomains)`; enforce `policy.max_depth`; stop when `len(seen) >= max_urls`; add to `seen`, append to queue, and `store.enqueue(queue_name="site_audit", normalized_url, priority=0, depth, source_crawler="SEOPlatformSiteAudit", project_crawl_id=crawl_id)`.
   - Enqueue `start_url` depth 0.
   - `_discover_sitemaps(engine, start_url, enqueue)` → sitemap URLs enqueued depth 1.
   - **Workers:** `workers = max(1, concurrency)`; shared lock; shared `in_flight`; each iteration:
     - if cancel event set → worker returns;
     - under lock: stop if `crawled >= max_urls`; pop next `(current, depth)` and increment `in_flight`, or if queue empty and `in_flight == 0` return; if queue empty but others in flight, sleep 0.01 and retry;
     - `outcome = await engine.crawl_url(current, depth, allow_reuse=True)`;
     - `save_audit_result(store, crawl_id, outcome)`;
     - under lock: if success increment `crawled`; enqueue each `outcome.discovered_urls` at `depth+1`; update `project_crawls` (`status="running"`, `urls_crawled=crawled`, `urls_discovered=len(seen)`);
     - `finally` under lock decrement `in_flight`.
   - Wait for all workers with `asyncio.gather`.
   - **Crawl-wide issues:** list stored audit results, `apply_crawl_wide_issues(results)` adds duplicate title/description and broken internal link issues, then each row's payload is written back with `upsert_project_crawl_url(crawl_id, url, payload=payload)`.
   - If cancel event set → `update_project_crawl(status="cancelled", urls_crawled, urls_discovered, finished_at)`.
   - Else → `update_project_crawl(status="completed", urls_crawled, urls_discovered, finished_at)`.
   - Exceptions during setup/workers/post-processing → `update_project_crawl(status="failed", error=str(exc), urls_crawled, urls_discovered, finished_at)`.
5. **Progress polling:** `GET /api/crawler/audit/{crawl_id}/status` calls `_owned_crawl` (404/403 via ownership), then computes:
   - `progress_percent = round(min(100.0, crawled / discovered * 100), 2)` if `urls_discovered > 0`;
   - `100.0` if `status == "completed"` and discovered is 0;
   - returns status, start URL, counts, error, timestamps.
6. **Results:** `GET /api/crawler/audit/{crawl_id}/results` checks ownership, calls `apply_crawl_wide_issues(list_audit_results(crawl_id))`, returns `{crawl_id, count, results}`.
7. **History:** `GET /api/crawler/audit/project/{project_id}/history` checks project ownership and returns `{project_id, count, crawls}` from `list_project_crawls`.
8. **Cancellation:** `POST /api/crawler/audit/{crawl_id}/cancel` checks ownership then `SiteAuditCrawler.cancel(crawl_id)`:
   - sets the crawl's cancel event (if registered);
   - if crawl not found → route 404;
   - if status already `completed`/`failed`/`cancelled` → returns row unchanged;
   - otherwise updates status to `"cancelling"` and returns it. Workers stop at next loop check; post-processing sets final `cancelled` and `finished_at`.
9. **State transition summary:** `queued → running → completed | cancelled | failed`; cancel request may set `cancelling` while workers unwind.

### 5.7 Development fixture workflow

Only when `DEBUG=true` and `ENABLE_DEV_FIXTURES=true`:

1. `POST /api/dev/fixtures/site-audit` invokes `seed_site_audit_fixture()`.
2. It creates a user (`dev-audit-owner@example.local` with UUID prefix) and project (`Development Site Audit Project`, default `root_url="https://example.com/"`), persists them via the store, issues a JWT with `create_access_token(user_id)`, and returns `{user_id, project_id, root_url, access_token, note}`.
3. The returned token can call `/api/crawler/audit/start` for that project until expiry (`720` minutes default). This is for local development only; there is no real signup/login flow.

### 5.8 JavaScript rendering trigger flow

1. Static fetch by `HttpFetcher` returns HTML.
2. Rendering is requested when `policy.render_js` is true (request `render_js=true` on either start endpoint) **or** `html_needs_render(html)` detects a JS shell (contains `<script`, and < 80 alphanumeric chars after stripping script/style tags).
3. Only attempted for HTTP status `< 400`.
4. `PageRenderer.render` validates URL, lazily launches one Chromium, opens a context/page, installs `page.route("**/*", _guard)` to validate every subresource URL (allows `data:`, `blob:`, `about:`), navigates with `settings.RENDER_WAIT_UNTIL` and `settings.RENDER_TIMEOUT_MS`, validates final URL, returns rendered HTML as `FetchResult`. If the rendered result is `ok` and has content, the engine replaces the static fetch result and proceeds to parse/hash/persist; `outcome.rendered=True`.
5. If render fails (error result), the engine keeps the static fetch result and still parses whatever static HTML it had.

---

## 6. Algorithms and Logic

### 6.1 URL normalization (`url_normalizer.normalize_url`)

Input: `raw_url`, optional `base_url`. Output: canonical absolute URL string or `None`.

1. Reject empty/non-string; strip whitespace; reject empty or strings starting with `#`.
2. Reject values starting with skipped schemes/prefixes: `javascript:`, `mailto:`, `tel:`, `data:`, `ftp:`, `file:`, `blob:`.
3. If `base_url` given, resolve with `urljoin(base_url, candidate)` (handles relative links and `<base href>`).
4. Parse URL; scheme must be `http` or `https` (lowercased).
5. Reject URLs containing username or password.
6. Require a hostname; encode via IDNA to ASCII, lowercase, strip trailing dot; reject on encoding error/empty.
7. Port handling: reject any explicit port not in `{80, 443}`; omit default port (`http` 80 / `https` 443) from netloc; keep non-default explicit allowed port (e.g., `https://host:80`, `http://host:443`).
8. Fragment is discarded (`urlunparse` called with empty fragment).
9. Path normalization `_normalize_path`:
   - empty → `/`;
   - split on `/`, drop empty and `.` segments; `..` pops previous segment;
   - each segment is `unquote`d, then `quote`d with unreserved + sub-delim-safe set, then unreserved percent-escapes decoded back to literal characters (uppercase hex normalized);
   - leading `/` always present; preserves trailing slash when original had one and path is not root.
10. Query normalization `_normalize_query`:
    - `parse_qsl(query, keep_blank_values=True)` retains blank values;
    - drop tracking params (`utm_*` prefix, exact names `fbclid`, `gclid`, `dclid`, `msclkid`, `mc_cid`, `mc_eid`, `igshid`, `yclid`, `_ga`, `_gl`, case-insensitive);
    - sort remaining `(key, value)` pairs, re-encode with `urlencode(doseq=True)`.
11. Reassemble `(scheme, netloc, path, "", query, "")`.

Deduplication helpers: `url_fingerprint` and `duplicate_url_key` both compute `sha256(utf8)` hex. They are exposed/tested but the queue dedup relies on the `urls.normalized_url` unique constraint and `crawl_queue` unique `(queue_name, normalized_url, queue_scope)` (plus in-memory matching in `MemoryStore.enqueue`).

### 6.2 Host/scope checks

- `hostname_of(url)` → IDNA ASCII lowercased hostname without trailing dot.
- `origin_of(url)` → `scheme://netloc` of the normalized URL.
- `is_same_host(url, host, include_subdomains=False)`:
  - hostname equals target → True;
  - else if `include_subdomains` and hostname ends with `"." + target` → True;
  - otherwise False.
- `in_scope(url, host, include_subdomains)` returns True when no host constraint; otherwise delegates to `is_same_host`.
- `is_homepage(url)` → normalized path is `/` (or empty) and query is empty.

### 6.3 URL discovery from a parsed page

`discover_from_page(parsed, scope=None, follow_nofollow=False)`:

1. Iterate `parsed.links`; skip links with `nofollow=True` unless `follow_nofollow`.
2. Deduplicate by normalized link URL.
3. If `scope is None` or `scope(url)` → internal list; else external list.
4. After links, include `parsed.canonical_url` if present and not already seen; append to internal only if in scope (or no scope).

- Global crawler: `scope=None` → all page links are treated as internal list and get depth+1; canonical also added. External discovery is driven separately by the engine (since engine passes `scope=None` when no `stay_on_host`), so `external` list is empty for global; its `discover_external` flag only affects the reuse branch and policy intent. (Confirmed by reading `crawl_url`: `scope=self.scope_allows if self.policy.stay_on_host else None`.)
- Site Audit: `scope=self.scope_allows` filters links by host/subdomain, so non-scope links go to `external` and `discover_external=False` keeps them out of `external_urls`.

### 6.4 Priority scoring (`features/global_crawler/priority.py`)

```
score = 100 * is_seed
      + 40  * is_homepage(url)
      + 30  / (1 + max(depth, 0))
      + 15  * log2(1 + max(inlink_count, 0))
      + 25  * min(staleness_ratio, 2)
      - 10  * max(error_count, 0)
score = round(score, 4)
```

- `staleness_ratio = hours_since_last_crawl / recrawl_interval_hours(url, inlink_count, changed_recently)`; if never crawled → `2.0`.
- `recrawl_interval_hours`:
  - homepage → 24 h;
  - `inlink_count >= 20` → 48 h;
  - `inlink_count >= 5` → 72 h;
  - otherwise → 168 h;
  - if `changed_recently` → `max(12, hours / 2)`.
- Naive datetimes are treated as UTC (`_aware`).
- Queue ordering is by `(-priority, created_at)`; recalc occurs when URLs are registered (`register_discovered_url`) and `indexer` persists `inlink_count` via link upserts.

Worked arithmetic example (from the formula, not measured data):

| URL | is_seed | homepage | depth | inlinks | never crawled | score |
| --- | --- | --- | --- | --- | --- | --- |
| `https://example.com/` seed | true | true | 0 | 0 | yes (+50) | `100+40+30+0+50 = 220.0` |
| deep page | false | false | 4 | 0 | yes (+50) | `6+0+50 = 56.0` |
| popular page | false | false | 1 | 25 | yes (+50) | `15 + 15*log2(26)=70.5066 + 50 = 135.5066` |
| obscure page | false | false | 1 | 0 | yes (+50) | `15+50 = 65.0` |

### 6.5 Content hashing, snapshots, freshness, and reuse

- `content_hash(bytes|str)` → SHA-256 hex (UTF-8 encoding for strings).
- `detect_content_change(previous, current)`: False if no current hash; True if no previous hash; else `previous != current`.
- Freshness: `is_fresh(last_crawled_at, ttl_seconds, now)` → `now - last_crawled_at <= ttl_seconds`; missing timestamp → False; naive timestamps treated as UTC.
- Page reuse (`should_reuse_page(page, ttl)`):
  1. page must exist;
  2. `http_status` must be present and `< 400` (error/unknown pages never reused);
  3. `content_hash` must be present;
  4. freshness checked against `last_successful_crawl_at or last_crawled_at`.
  - Reuse returns stored `html` re-parsed and rediscovered, with `reused=True`; no HTTP fetch and no new `pages` write, but a `crawl_history` row is written and global `index_outcome` re-registers discovered links (they dedup in queue).
  - Default `PAGE_REUSE_TTL_SECONDS = 86400` (24 h) and each `CrawlPolicy.reuse_ttl_seconds` uses the same setting.
- Recrawl cadence: `_persist_page` sets `pages.freshness_seconds = interval*3600` and `next_crawl_at = now + interval` using `recrawl_interval_hours` with the URL's current `inlink_count` and `changed_recently=outcome.changed`.
- `GlobalCrawler._due_recrawls` uses page `freshness_seconds` (or global TTL) and `is_fresh(last_crawled_at)` to decide whether a stored URL is due. It skips URLs whose `crawl_status` is `None`, `queued`, `discovered`, or `blocked_by_ssrf`. Due URLs are enqueued with `recrawl=True`, which re-opens queue rows only from terminal states (`done`, `failed`, `skipped`) and leaves active rows alone.
- Snapshots: `_persist_page` adds a `page_snapshots` row only when `content_hash` exists and differs from `latest_snapshot(url_id).content_hash` (or no prior snapshot). Repeated crawls with identical content do not create new snapshots.

### 6.6 Queue dedup and status machine (`crawl_queue`)

Logical unique key: `(queue_name, normalized_url, queue_scope)` where `queue_scope` is generated as `COALESCE(project_crawl_id::text, 'global')`. Global queue uses `queue_name="global"`, `project_crawl_id=NULL`; Site Audit uses `queue_name="site_audit"` with `project_crawl_id=crawl_id`.

On enqueue (`MemoryStore.enqueue` / `PostgresStore.enqueue` `ON CONFLICT DO UPDATE`):

- `priority = max(existing.priority, incoming.priority)` (Memory: updates only when incoming priority greater; Postgres: `GREATEST`).
- `depth = min(existing.depth, incoming.depth)` (Postgres `LEAST`; Memory only updates depth when recrawl re-opens or new record).
- `is_seed = existing.is_seed OR incoming.is_seed`.
- If existing status is `pending`, `in_progress`, or `retrying` → keep status (no duplicate row, no reset).
- If `recrawl=True` and existing status is `done`, `failed`, or `skipped` → reopen as `pending` with `retry_count=0` and updated depth.
- Otherwise (terminal without recrawl) → status unchanged (e.g., completed URL re-discovered is not recrawled unless recrawl requested).
- New rows get `status="pending"`, `retry_count=0`, timestamps.

Global run loop transitions:

```
pending/retrying --(picked)--> in_progress
in_progress --(success)--> done
in_progress --(skipped)--> skipped
in_progress --(retryable & retry_count < FAILED_URL_MAX_RETRIES)--> retrying (retry_count+1)
in_progress --(non-retryable or retries exhausted)--> failed
in_progress --(exception & retry_count < max)--> pending (retry_count+1)
in_progress --(exception & retries exhausted)--> failed
in_progress --(process restart/start)--> pending (resumed by _resume_interrupted)
```

Retryable statuses: `failed`, `robots_unavailable`, `retrying` (`statuses.RETRYABLE_STATUSES`). Note `failed` is terminal from the queue-row perspective only when retries are exhausted; while retrying, status becomes `retrying` so `_next_item` picks it up again.

Site Audit queue rows are enqueued with `status="pending"` and are not updated to done/failed by the Site Audit crawler (`save_audit_result` writes `project_crawl_urls` and `audit_results`; local worker queue drives execution). So `crawl_queue` for `site_audit` is effectively an audit/enqueue log row per URL in current code.

### 6.7 Politeness and adaptive scheduling (`DomainScheduler`)

`min_interval(crawl_delay) = max(default_delay_seconds, crawl_delay or 0, 60 / urls_per_minute)`

- Global policy: `urls_per_minute = 60.0` → 1 s floor; `default_delay_seconds = 1.0` normally, `0.0` when `DEBUG` is true.
- Site Audit policy: `default_delay_seconds = max(0, 60/urls_per_minute)`; `urls_per_minute` defaults 30 → 2 s floor; with the configured route bounds (1..600) and per-crawl override.
- Every request acquires `state.lock`, sleeps until `state.next_allowed_at`, performs the fetch, then releases with computed delay.
- Adaptive multiplier `record_status`:
  - `status is None` (network/timeout error): errors+1, multiplier ×1.5 (capped 32);
  - `429`: errors+1, multiplier `max(2.0, multiplier × 2)` (capped 32);
  - `>= 500`: errors+1, multiplier ×1.5;
  - `>= 400` (other 4xx): errors+1, multiplier ×1.2;
  - `< 400`: errors reset to 0, multiplier ×0.9 down to floor 1.0.
- On release: `interval = min_interval(crawl_delay) * multiplier`; if numeric `Retry-After` from response is larger, interval = Retry-After; `next_allowed_at = monotonic() + interval`.
- `snapshot()` exposes per-domain multiplier, consecutive_errors, last_status for diagnostics (not exposed through any API route).

### 6.8 HTTP fetching algorithm (`HttpFetcher`)

**Per-purpose content-type filtering (`_content_type_allowed`):**

| Purpose | Allowed |
| --- | --- |
| `robots` | empty content-type, `text/*`, `text/plain`, `text/html`, `application/octet-stream` |
| `sitemap` | empty, XML/gzip/text/octet-stream list, types ending `+xml`, `text/*` |
| `asset` | `is_asset_content_type`: listed CSS/JS/image/font types or `image/*`, `font/*`, excluding executable hints |
| page (default) | empty content-type allowed; otherwise must match/start with `text/html` or `application/xhtml+xml`; reject anything starting with `application/zip`, executable hints, `application/octet-stream`, `application/pdf`, `audio/`, `video/` |

Disallowed content type → `FetchResult(error="unsupported_content_type", blocked_reason="unsupported_content_type")`; in `crawl_url` this maps to `skipped`.

**Redirect handling (`_fetch_with_redirects`):**

- `follow_redirects=False` at client level; loops `max_redirects + 1` times (default 6 requests: original + 5 redirects).
- Tracks visited URLs; revisiting → `error="redirect_loop"`, `blocked_reason="redirect_loop"`.
- Each hop validates target via `validate_public_target` before request (unless `skip_safety_checks`).
- `301/302/303/307/308`: append `{url, status_code, location}` to chain; missing location → `error="redirect_missing_location"` with no `blocked_reason`, so `crawl_url` records the outcome as `failed` rather than `skipped`.
- Resolve `Location` relative to current URL and normalize (`normalize_url(urljoin(...))`); invalid → `invalid_redirect` + `blocked_reason`.
- Validate next URL before continuing.
- Exceeding loop count → `too_many_redirects` + `blocked_reason`.

**Retries (`_request_with_retries`):**

- Up to `max_retries + 1` attempts (default `max_retries=3` → 4 attempts).
- Retry on status in `{429, 500, 502, 503, 504}` while attempts remain: delay `retry_backoff_seconds * 2**attempt` (default 0.5 s, 1 s, 2 s...) raised to numeric `Retry-After` if larger; then retry.
- Retry on `httpx.TimeoutException` / `httpx.NetworkError` with backoff; after exhausting attempts re-raise (outer `fetch` converts to `TimeoutException` → `error="timeout"`, or `HTTPError` → error string).
- Non-retryable responses returned immediately (including 404, 403, 401, 400).

**Streaming/byte limits (`_stream_once`):**

- Streams response chunks; stops once accumulated size exceeds limit; appends only the partial chunk that fits; marks `truncated=True`.
- Limit is `ASSET_MAX_BYTES` (2,000,000) for asset requests (asset requests are the only ones passing conditional headers), else `FETCH_MAX_BYTES` (5,000,000).
- When truncated, fetch result gets `error="response_too_large"`, which later makes crawl outcome `FAILED` even though partial body/status are retained.

**Local caches in `HttpFetcher`:**

- `_cache`: stores successful `robots` and `sitemap` fetch results keyed `f"{purpose}:{normalized_url}"` for the lifetime of the fetcher instance (fetchers are process-wide via `runtime.py`, so cache persists across crawls until reset).
- `asset_cache`: fresh cached assets served without network; conditional headers sent for assets with stored `ETag`/`Last-Modified`; HTTP 304 with cached entry returns 200 with cached content/headers; only status 200 asset responses stored.

### 6.9 robots.txt parsing and matching algorithm (`robots.py`)

**Parsing (`parse_robots_txt(text, user_agent)`):**

- HTML-looking responses (`<!doctype`, `<html`, `<head` after lstrip/lower) → policy with `fetch_state=INVALID_RESPONSE`, `fetch_error="robots_response_was_html"`, `fetched_ok=False`. Since `INVALID_RESPONSE` is temporary, URL crawling returns `robots_unavailable` (retryable), not allow.
- Otherwise iterate lines; strip `#` comments; split `field: value`; lowercase field names:
  - `Sitemap` fields recorded regardless of group (`policy.sitemaps`).
  - `User-agent` starts/extends a group; group flush semantics: if already started and current group has rules, flush; if started with agents only and no rules and no crawl delay, keep appending agent; elif started, flush. Group is flushed at EOF too.
  - Within a started group: `Disallow` non-empty → deny rule (length=pattern length); empty Disallow ignored (allow everything); `Allow` non-empty → allow rule; `Crawl-delay` parsed float (invalid ignored).
- `policy_for_status(status_code, user_agent, error)`:
  - 4xx → `allow_all=True`, `fetched_ok=True`, `fetch_state=NOT_FOUND`;
  - 5xx → `TEMPORARILY_UNAVAILABLE`;
  - error text contains `"timeout"` → `TEMPORARILY_UNAVAILABLE`; other errors → `FETCH_ERROR`;
  - `raw_text` set to error or fallback label.

**Evaluation (`RobotsPolicy.can_fetch(url)`):**

1. Temporary fetch state or `deny_all` → False. `allow_all` → True.
2. Path to test = `parsed.path or "/"`, plus `?query` if present.
3. Select best group `_best_group`: for each group, if any agent (other than `*`) equals token or token starts with agent → merge into specific group; else if group has `*` agent → merge into wildcard. Return specific if any, else wildcard. Merging concatenates rules and takes last non-None crawl delay.
4. No matching group or no rules → True.
5. Find matching rule: compile pattern to regex — `*` → `.*`; trailing `$` → `$`; other chars escaped; if pattern doesn't end with `$`, append `.*`; match anchored at start `^`. Among matching rules choose the longest pattern length; equal length: Allow wins over Disallow.
6. No matched rule → True; else matched rule's `allow` value.

**Client/cache:**

- `RobotsCache` keyed `origin|user_agent`; TTL 86,400 s for `fetched_successfully`/`not_found`; 30 s for temporary/fetch-error/invalid states so failures are retried soon.
- `RobotsClient.policy_for(url)` caches after fetch. It fetches `{scheme}://{netloc}/robots.txt` with `purpose="robots"` and `check_robots=False` (flag ignored by fetcher; robots checks are in the manager).
- Server logs a warning for non-cacheable fetch states (via `logging`).

### 6.10 SSRF validation and DNS pinning algorithm

- `is_public_ip`:
  1. Parse via `ipaddress.ip_address` (invalid → False).
  2. IPv6 with `ipv4_mapped` → evaluate mapped IPv4.
  3. Reject if text equals any `BLOCKED_METADATA_IPS` (both original and normalized checks in code).
  4. Reject multicast, unspecified, reserved, private, loopback, link-local.
  5. Require `is_global`.
- Hostnames: lowercase/strip trailing dot; reject exact blocked names, suffix matches on blocked suffixes, `0.0.0.0`.
- Resolution: `resolve_hostname` uses `socket.getaddrinfo(hostname, None, type=SOCK_STREAM)` and unique IPs; DNS failure → `TargetBlockedError`.
- `validate_hostname_or_ip`: blocklisted name first; IP literals must be public; hostnames resolve and **all** answers must be public (any private answer rejects the whole hostname).
- `validate_public_target`: only `http`/`https`; hostname required; delegates host validation. `assert_redirect_target_safe` aliases it (used conceptually for every redirect hop; fetcher calls `validate_public_target` directly).
- `PinningNetworkBackend.connect_tcp(host, port)`:
  1. `validate_hostname_or_ip(host, resolver)` → validated public IP list;
  2. iterate IPs, connect inner backend to the IP (original hostname is not passed to DNS again);
  3. check peer address from `server_addr`/`peername` is public; if not, close stream and raise;
  4. remember `last_pinned_ip`.
  - Unix sockets always blocked.
- `build_pinned_transport` injects the backend into `httpx.AsyncHTTPTransport._pool._network_backend`; `SafeTransport` additionally wraps inner transport and validates URL before and after request handling.
- Rendering path: `PageRenderer.render` validates initial URL, each subresource request URL in the route guard (aborts blocked requests), and the final URL after navigation.

### 6.11 JavaScript shell heuristic (`html_needs_render`)

- If HTML lacks `<script` → False.
- Lowercase HTML; remove literal tokens `<script`, `</script>`, `<style`, `</style>`; keep only alphanumeric characters; if length < 80 → True (appears to be a JS shell), else False.
- Triggered in `crawl_url` when `policy.render_js` is true or heuristic true, and HTTP status < 400.

### 6.12 Site Audit issue rules

**Per-page (`issues_for_outcome`):**

| Code | Condition |
| --- | --- |
| `blocked_by_robots` | `outcome.robots_blocked` True |
| `http_error` | `outcome.http_status >= 400` |
| `redirect` | `outcome.redirect_chain` non-empty |
| `missing_title` | parsed page exists and title empty |
| `missing_meta_description` | parsed page exists and meta description empty |
| `missing_h1` | parsed page exists and `headings["h1"]` empty |
| `image_missing_alt` | any parsed image with empty alt (one issue per image, message includes `src`) |

**Crawl-wide (`apply_crawl_wide_issues`, run at crawl end and again when serving results):**

| Code | Condition |
| --- | --- |
| `duplicate_title` | non-empty title appears on more than one result URL |
| `duplicate_meta_description` | non-empty meta description appears on more than one result URL |
| `broken_internal_link` | a result's `internal_links` contains a URL present in the same crawl result set with `http_status >= 400`; also sets payload `broken_links` list |
| `broken_internal_link` limitation | Detection uses the stored crawl result's `http_status` from each page result; links to URLs not crawled in this crawl are not flagged broken here. |

**Progress calculation (`audit_status`):**

- `urls_discovered > 0` → `round(min(100.0, (urls_crawled / urls_discovered) * 100), 2)`;
- else if status == `completed` → 100.0; else 0.0.
- `urls_crawled` counts successful outcomes only (increment on `is_successful_crawl`); `urls_discovered` is `len(seen)` (all scope-valid URLs queued, capped by `max_urls`, including ones not yet crawled).

### 6.13 Sitemap parsing algorithm

- Decompress gzip if bytes start with `0x1f8b` or content-type contains `gzip`; on decompress failure use original bytes; decode UTF-8 with replacement.
- Parse XML via `ElementTree.fromstring`; parse error → `([], [])`.
- Strip XML namespaces by taking local name after `}`.
- Root local name `sitemapindex`: iterate `<sitemap>` children → their `<loc>` text normalized → nested sitemap list.
- Otherwise: iterate all elements; for each `<loc>` text normalized → page URL list (duplicates not removed here; `unique_normalized` exists separately).
- `discover_sitemap_page_urls` dedups final page list with membership check and sitemap queue with `seen_sitemaps`.

---

## 7. Database Architecture

### 7.1 Overview

- **Database:** PostgreSQL (Supabase-compatible) accessed with psycopg 3. `database/shared/crawler.sql` starts with `CREATE EXTENSION IF NOT EXISTS pgcrypto;` to provide `gen_random_uuid()`.
- **Schema source files:**
  - `database/shared/crawler.sql` — 12 shared public-crawl tables.
  - `database/features/global_crawler.sql` — 2 global run metadata tables (currently unused by Python).
  - `database/features/site_audit.sql` — 3 project audit tables.
  - `database/migrations/001_crawler_system.sql` — psql `\i` script applying the three files above in order.
  - `database/migrations/002_crawler_finalize.sql` — additive migration adding `crawl_queue.retry_count`, `asset_cache`, and `project_crawls.max_depth` / `include_subdomains` / `render_js` (uses `IF NOT EXISTS`; re-applying duplicate column adds is harmless).
- **Application of schema:** Manual only. No migration runner and no automatic DDL execution in code (`PostgresStore` docstring: "Does not apply migrations."). `database/schema.sql` is a comment-only guide and references `scripts/apply_schema.py`, which is **not present** in this repository.
- **Startup check:** `PostgresStore.tables_ready()` only verifies that table `urls` exists in schema `public`; it does not verify the other 16 tables or column versions.
- **Backend selection:** `init_store()`:
  - `USE_MEMORY_STORE=true` → `MemoryStore` (no database).
  - otherwise → `DATABASE_URL` required; `PostgresStore`; startup fails if connection fails or `urls` table missing.
- **Row Level Security:** No policies and no `ENABLE ROW LEVEL SECURITY` statements exist (`database/policies/` contains only `.gitkeep`). Access control is entirely at the application layer (JWT + project ownership for audit routes; admin secret for global start/stop; read-only crawler endpoints are public).
- **Connection handling:** `PostgresStore` opens a new synchronous psycopg connection per store method call and executes it in `asyncio.to_thread` (`_fetchone_sync`, `_fetchall_sync`, `_execute_sync`); each function commits and closes via context managers. No connection pool is configured. `shared/database/connection.py` uses the same synchronous approach for health checks.

### 7.2 Shared crawler tables (`database/shared/crawler.sql`)

#### `users`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `email` | `TEXT NOT NULL UNIQUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Used for JWT `sub` lookup and ownership checks. `/api/dev/fixtures/site-audit` creates fixture users.

#### `projects`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `owner_id` | `UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE` |
| `name` | `TEXT NOT NULL` |
| `root_url` | `TEXT` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Index: `idx_projects_owner_id(owner_id)`. Project ownership drives Site Audit authorization.

#### `domains`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `hostname` | `TEXT NOT NULL UNIQUE` |
| `url_count` | `INTEGER NOT NULL DEFAULT 0` |
| `discovered_from` | `TEXT` |
| `last_crawled_at` | `TIMESTAMPTZ` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

`url_count` is never updated by current code; `discovered_from` is set for external domains in `indexer.index_outcome`; `last_crawled_at` is set by `_persist_page`.

#### `websites`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `origin` | `TEXT NOT NULL UNIQUE` |
| `hostname` | `TEXT` |
| `domain_id` | `UUID REFERENCES domains(id)` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Index: `idx_websites_hostname(hostname)`. Upserted by origin (`scheme://netloc`); `domain_id` not populated by current code.

#### `urls` — central URL registry
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `normalized_url` | `TEXT NOT NULL UNIQUE` |
| `hostname`, `scheme` | `TEXT` |
| `domain_id` | `UUID REFERENCES domains(id)` |
| `website_id` | `UUID REFERENCES websites(id)` |
| `source_crawler` | `TEXT` |
| `crawl_status` | `TEXT NOT NULL DEFAULT 'discovered'` |
| `depth` | `INTEGER NOT NULL DEFAULT 0` |
| `inlink_count` | `INTEGER NOT NULL DEFAULT 0` |
| `error_count` | `INTEGER NOT NULL DEFAULT 0` |
| `is_seed` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `last_http_status` | `INTEGER` |
| `first_seen_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `last_crawled_at` | `TIMESTAMPTZ` |
| `next_crawl_at` | `TIMESTAMPTZ` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Indexes: `idx_urls_hostname(hostname)`, `idx_urls_next_crawl_at(next_crawl_at)`, `idx_urls_crawl_status(crawl_status)`.

`PostgresStore.upsert_url` merges existing row in Python via `merge_url_record` and writes with `ON CONFLICT (normalized_url) DO UPDATE`: preserves non-discovery `crawl_status` when incoming is `discovered`/`queued`, takes `LEAST` depth, `COALESCE` for optional fields, OR for `is_seed`. `links` first-insert increments `inlink_count`. `domain_id`/`website_id` not populated by current code. Also note `merge_url_record` computes `first_seen_at`/`created_at` for memory records but the Postgres INSERT column list does not include `first_seen_at` (uses schema default).

#### `pages` — current page data per URL
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `url_id` | `UUID NOT NULL UNIQUE REFERENCES urls(id) ON DELETE CASCADE` |
| `http_status` | `INTEGER` |
| `final_url` | `TEXT` |
| `canonical_url` | `TEXT` |
| `title`, `meta_description`, `robots_meta` | `TEXT` |
| `content_hash` | `TEXT` |
| `headings` | `JSONB NOT NULL DEFAULT '{}'` |
| `images` | `JSONB NOT NULL DEFAULT '[]'` |
| `html` | `TEXT` |
| `redirect_chain` | `JSONB NOT NULL DEFAULT '[]'` |
| `source_crawler` | `TEXT` |
| `freshness_seconds` | `INTEGER` |
| `last_crawled_at`, `last_successful_crawl_at`, `next_crawl_at` | `TIMESTAMPTZ` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Indexes: `idx_pages_content_hash`, `idx_pages_last_crawled_at`, `idx_pages_http_status`. `upsert_page(url_id, ...)` uses `ON CONFLICT (url_id) DO UPDATE`, preserving `last_successful_crawl_at` via `COALESCE(EXCLUDED.last_successful_crawl_at, pages.last_successful_crawl_at)`.

#### `links` — directed link graph
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `source_url`, `target_url` | `TEXT NOT NULL` |
| `source_url_id`, `target_url_id` | `UUID REFERENCES urls(id) ON DELETE SET NULL` |
| `anchor_text`, `rel` | `TEXT` |
| `nofollow`, `is_internal` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `source_crawler` | `TEXT` |
| `first_seen_at`, `last_seen_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| Unique | `UNIQUE (source_url, target_url)` |

Indexes: `idx_links_target_url(target_url)`, `idx_links_source_url(source_url)`. `source_url_id`/`target_url_id` are not populated by current code; `source_crawler` is passed but not included in the `PostgresStore.upsert_link` INSERT column list (exists only in memory store). On first insert Postgres increments target URL `inlink_count`; on conflict it updates `anchor_text`, `rel`, `nofollow`, `last_seen_at`.

### 7.3 Remaining tables

#### `crawl_queue`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `queue_name` | `TEXT NOT NULL` |
| `normalized_url` | `TEXT NOT NULL` |
| `priority` | `DOUBLE PRECISION NOT NULL DEFAULT 0` |
| `depth` | `INTEGER NOT NULL DEFAULT 0` |
| `status` | `TEXT NOT NULL DEFAULT 'pending'` |
| `retry_count` | `INTEGER NOT NULL DEFAULT 0` |
| `project_crawl_id` | `UUID` (no FK in SQL) |
| `queue_scope` | `TEXT GENERATED ALWAYS AS (COALESCE(project_crawl_id::text, 'global')) STORED` |
| `source_crawler` | `TEXT` |
| `is_seed` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Indexes: unique `idx_crawl_queue_unique_item(queue_name, normalized_url, queue_scope)`; `idx_crawl_queue_status_priority(queue_name, status, priority DESC)`; `idx_crawl_queue_retry(status, retry_count)`. Used for global queue and Site Audit per-URL enqueue rows.

#### `crawl_history`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `url_id` | `UUID REFERENCES urls(id) ON DELETE SET NULL` |
| `normalized_url` | `TEXT NOT NULL` |
| `source_crawler` | `TEXT NOT NULL` |
| `http_status` | `INTEGER` |
| `crawl_status` | `TEXT NOT NULL` |
| `content_hash` | `TEXT` |
| `error` | `TEXT` |
| `reused` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `crawled_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Indexes: `idx_crawl_history_url(normalized_url, crawled_at DESC)`, `idx_crawl_history_source(source_crawler, crawled_at DESC)`. Written by `_record_history` for every crawl attempt path (including early skips/blocks/reuse).

#### `robots_cache`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `origin` | `TEXT NOT NULL` |
| `user_agent` | `TEXT NOT NULL` |
| `body` | `TEXT` |
| `policy_json` | `JSONB NOT NULL DEFAULT '{}'` |
| `status_code` | `INTEGER` |
| `fetched_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| Unique | `UNIQUE (origin, user_agent)` |

Store methods `get_robots_cache` / `set_robots_cache` exist in both stores, but **no runtime code calls them**; `RobotsClient` uses its in-memory `RobotsCache` only.

#### `page_snapshots`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `url_id` | `UUID NOT NULL REFERENCES urls(id) ON DELETE CASCADE` |
| `content_hash` | `TEXT` |
| `http_status` | `INTEGER` |
| `title` | `TEXT` |
| `source_crawler` | `TEXT` |
| `captured_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Index: `idx_page_snapshots_url_id(url_id, captured_at DESC)`. One row per detected content hash change.

#### `asset_cache`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `normalized_url` | `TEXT NOT NULL UNIQUE` |
| `content_type`, `etag`, `last_modified`, `cache_control` | `TEXT` |
| `size_bytes`, `status_code` | `INTEGER` |
| `fetched_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| `expires_at` | `TIMESTAMPTZ` |

Index: `idx_asset_cache_expires_at(expires_at)`. Table exists in `crawler.sql` and migration 002, but the code uses only the in-memory `AssetCache`; there are no store methods for this table.

#### `global_crawler_runs` and `global_crawler_seeds` (`database/features/global_crawler.sql`)
- `global_crawler_runs`: `id UUID PK`, `status TEXT NOT NULL DEFAULT 'idle'`, `seed_urls JSONB NOT NULL DEFAULT '[]'`, `urls_crawled INT`, `urls_failed INT`, `started_at`, `finished_at`, `created_at`, `updated_at`; index `idx_global_crawler_runs_status(status, started_at DESC)`.
- `global_crawler_seeds`: `id UUID PK`, `normalized_url TEXT NOT NULL UNIQUE`, `enabled BOOLEAN NOT NULL DEFAULT TRUE`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **Not referenced by any Python code.** Global run state lives in the `GlobalCrawler` instance and queue lives in `crawl_queue`; seeds come from request payload or `GLOBAL_SEED_URLS`.

#### `project_crawls` (`database/features/site_audit.sql`)
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `project_id` | `UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE` |
| `start_url` | `TEXT NOT NULL` |
| `status` | `TEXT NOT NULL DEFAULT 'queued'` |
| `max_urls` | `INTEGER NOT NULL DEFAULT 500` |
| `max_depth` | `INTEGER` |
| `concurrency` | `INTEGER NOT NULL DEFAULT 2` |
| `urls_per_minute` | `NUMERIC NOT NULL DEFAULT 30` |
| `include_subdomains`, `render_js` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `urls_crawled`, `urls_discovered` | `INTEGER NOT NULL DEFAULT 0` |
| `error` | `TEXT` |
| `started_at`, `finished_at`, `created_at`, `updated_at` | `TIMESTAMPTZ` (`created_at`/`updated_at` default `NOW()`) |

Indexes: `idx_project_crawls_project_id(project_id, created_at DESC)`, `idx_project_crawls_status(status)`. Migration 002 adds `max_depth`, `include_subdomains`, `render_js` for databases created before them.

#### `project_crawl_urls`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `project_crawl_id` | `UUID NOT NULL REFERENCES project_crawls(id) ON DELETE CASCADE` |
| `url_id` | `UUID REFERENCES urls(id) ON DELETE SET NULL` |
| `normalized_url` | `TEXT NOT NULL` |
| `http_status` | `INTEGER` |
| `crawl_status` | `TEXT` |
| `reused` | `BOOLEAN NOT NULL DEFAULT FALSE` |
| `payload` | `JSONB NOT NULL DEFAULT '{}'` |
| `created_at`, `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |
| Unique | `UNIQUE (project_crawl_id, normalized_url)` |

Index: `idx_project_crawl_urls_crawl(project_crawl_id)`. **Code gap:** `PostgresStore.upsert_project_crawl_url` only inserts/updates `http_status`, `crawl_status`, `reused`; it does not write `payload` or `url_id`. In Postgres, the POST-crawl write-back of crawl-wide issues into `payload` therefore does not persist (the API re-computes crawl-wide issues from `audit_results` when serving `/results`, so responses still include them). `MemoryStore.upsert_project_crawl_url` does store `payload`.

#### `audit_results`
| Column | Type / constraints |
| --- | --- |
| `id` | `UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| `project_crawl_id` | `UUID NOT NULL REFERENCES project_crawls(id) ON DELETE CASCADE` |
| `project_id` | `UUID REFERENCES projects(id) ON DELETE CASCADE` |
| `normalized_url` | `TEXT NOT NULL` |
| `http_status` | `INTEGER` |
| `title`, `meta_description`, `canonical_url` | `TEXT` |
| `payload` | `JSONB NOT NULL DEFAULT '{}'` |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` |

Indexes: `idx_audit_results_crawl(project_crawl_id, created_at)`, `idx_audit_results_project(project_id)`. **Code gap:** `PostgresStore.add_audit_result` inserts only `project_crawl_id`, `normalized_url`, `http_status`, `title`, `meta_description`, `canonical_url`, `payload`; `project_id` is left NULL. There is no unique constraint on `(project_crawl_id, normalized_url)`, so re-crawling a URL appends another result row. In `MemoryStore`, `list_project_crawls` filters by project id and sorts descending; Postgres uses `ORDER BY created_at DESC`.

### 7.4 Entity-relationship diagram

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ PROJECT_CRAWLS : has
    PROJECT_CRAWLS ||--o{ PROJECT_CRAWL_URLS : records
    PROJECT_CRAWLS ||--o{ AUDIT_RESULTS : produces
    PROJECTS ||--o{ AUDIT_RESULTS : "project_id (nullable, not populated)"
    URLS ||--o| PAGES : "current page"
    URLS ||--o{ PAGE_SNAPSHOTS : "hash history"
    URLS ||--o{ CRAWL_HISTORY : "crawl attempts"
    URLS ||--o{ LINKS : "source/target ids (nullable)"
    URLS ||--o{ PROJECT_CRAWL_URLS : "url_id (nullable)"
    DOMAINS ||--o{ WEBSITES : "domain_id (nullable)"
    CRAWL_QUEUE }o--|| PROJECT_CRAWLS : "project_crawl_id (no FK, nullable)"

    USERS {
        uuid id PK
        text email UK
    }
    PROJECTS {
        uuid id PK
        uuid owner_id FK
        text name
        text root_url
    }
    DOMAINS {
        uuid id PK
        text hostname UK
        text discovered_from
    }
    WEBSITES {
        uuid id PK
        text origin UK
        text hostname
    }
    URLS {
        uuid id PK
        text normalized_url UK
        text crawl_status
        int depth
        int inlink_count
        int error_count
        bool is_seed
        timestamptz next_crawl_at
    }
    PAGES {
        uuid id PK
        uuid url_id FK,UK
        int http_status
        text content_hash
        jsonb headings
        jsonb images
        text html
        int freshness_seconds
    }
    LINKS {
        uuid id PK
        text source_url
        text target_url
        bool nofollow
        bool is_internal
    }
    CRAWL_QUEUE {
        uuid id PK
        text queue_name
        text normalized_url
        float priority
        text status
        int retry_count
        uuid project_crawl_id
    }
    CRAWL_HISTORY {
        uuid id PK
        uuid url_id FK
        text normalized_url
        text crawl_status
        bool reused
    }
    PAGE_SNAPSHOTS {
        uuid id PK
        uuid url_id FK
        text content_hash
    }
    ROBOTS_CACHE {
        uuid id PK
        text origin
        text user_agent
        jsonb policy_json
    }
    ASSET_CACHE {
        uuid id PK
        text normalized_url UK
        text etag
        timestamptz expires_at
    }
    GLOBAL_CRAWLER_RUNS {
        uuid id PK
        text status
        jsonb seed_urls
    }
    GLOBAL_CRAWLER_SEEDS {
        uuid id PK
        text normalized_url UK
        bool enabled
    }
    PROJECT_CRAWLS {
        uuid id PK
        uuid project_id FK
        text start_url
        text status
        int urls_crawled
        int urls_discovered
    }
    PROJECT_CRAWL_URLS {
        uuid id PK
        uuid project_crawl_id FK
        text normalized_url
        jsonb payload
    }
    AUDIT_RESULTS {
        uuid id PK
        uuid project_crawl_id FK
        text normalized_url
        int http_status
        jsonb payload
    }
```

### 7.5 Store-method to table mapping

| Store method group | Tables touched (Postgres) | Memory store equivalent |
| --- | --- | --- |
| `get_user`, `upsert_user` | `users` | `users` dict |
| `get_project`, `upsert_project` | `projects` | `projects` dict |
| `upsert_domain`, `get_domain`, `list_domains` | `domains` | `domains` dict |
| `upsert_website` | `websites` | `websites` dict |
| `upsert_url`, `get_url`, `list_urls` | `urls` | `urls` dict + `merge_url_record` |
| `upsert_page`, `get_page_by_url`, `list_pages` | `pages` (+ join `urls` in `get_page_by_url`) | `pages` keyed by url_id; `get_page_by_url` joins via `urls` |
| `upsert_link`, `list_links` | `links` (+ `urls.inlink_count` on new link) | `links` list; `upsert_link` increments `urls.inlink_count` on first insert |
| `add_snapshot`, `latest_snapshot` | `page_snapshots` | `snapshots` list |
| `add_history`, `list_history` | `crawl_history` | `history` list (latest `limit` return) |
| `enqueue`, `list_queue`, `update_queue_item` | `crawl_queue` | `queue` dict keyed by id with in-memory dedup logic |
| `get_robots_cache`, `set_robots_cache` | `robots_cache` | `robots_cache` dict (currently unused by crawler runtime) |
| `create_project_crawl`, `get_project_crawl`, `update_project_crawl`, `list_project_crawls` | `project_crawls` | `project_crawls` dict |
| `upsert_project_crawl_url`, `list_project_crawl_urls` | `project_crawl_urls` (payload not persisted in Postgres) | `project_crawl_urls` dict keyed `(crawl_id, normalized_url)` including payload |
| `add_audit_result`, `list_audit_results` | `audit_results` | `audit_results` list |
| `stats` | counts on 8 tables (`domains`, `websites`, `urls`, `pages`, `links`, `crawl_queue`, `crawl_history`, `page_snapshots`) | counts of corresponding in-memory collections |

### 7.6 Backend parity and schema observations

| Observation | Detail / impact |
| --- | --- |
| MemoryStore vs PostgresStore parity differences | Postgres `update_queue_item` only writes `status` and `retry_count`; memory writes arbitrary fields. `upsert_project_crawl_url` persists payload only in memory. Postgres enforces unique constraints; memory mimics dedup only for queue/enqueue and keys by dict key for URLs/pages. `add_history` stores `url_id` memory without FK validation. |
| `project_crawl_urls.url_id` never set | Both stores leave it NULL; no link from audit URL rows to shared `urls.id` even though `payload` is in `project_crawl_urls`/`audit_results`. |
| `audit_results.project_id` never set | `add_audit_result` does not pass project id; the column and its index exist but stay NULL in Postgres. Querying audit results by project requires join through `project_crawls`. |
| `project_crawl_urls.payload` write-back limitation | Postgres ignores `payload` in `upsert_project_crawl_url`, so crawl-wide issue updates saved by `SiteAuditCrawler.run` land only in memory store; `/results` recomputes `apply_crawl_wide_issues` over `audit_results` rows, which carries the full per-page payload written by `add_audit_result`. |
| Unused tables | `global_crawler_runs`, `global_crawler_seeds`, `asset_cache` have no Python references; `robots_cache` has store methods but no runtime caller. |
| Unpopulated FK columns | `domains.url_count`, `websites.domain_id`, `urls.domain_id`, `urls.website_id`, `links.source_url_id`, `links.target_url_id`, `project_crawl_urls.url_id`, `audit_results.project_id` are not populated by current code. |
| No RLS | Application credentials with direct `DATABASE_URL` access bypass any row-level concept; ownership relies on `require_project_owner` in routes. |
| Manual migrations | Schema must be applied manually (e.g., psql `\i`) before `init_store()` succeeds. `tables_ready()` only checks `urls`. |
| Duplicate audit results | `audit_results` has no unique constraint on `(project_crawl_id, normalized_url)`; `add_audit_result` always inserts. Normal crawls visit each URL once because of the local `seen` set, but repeated saves/re-processing could duplicate rows. |
| JSONB storage | `headings`, `images`, `redirect_chain`, `policy_json`, `payload` are JSONB in Postgres; memory store keeps Python dicts/lists. |

---

## 8. API Endpoints

All routes are registered in `backend/main.py` via `register_routers()` unless noted. Only the endpoints below exist on the running FastAPI app; other feature `routes.py` files are placeholder modules never included in `main.py`.

**Authentication summary**

| Mechanism | Used by | Header / token |
| --- | --- | --- |
| None (public) | `/health`, `/health/db`, `/crawler`, `/crawler/site-audit`, `GET /api/crawler/global/{status,queue,stats}`, `GET /api/v1/site-audit/health` | — |
| Shared admin secret (`require_crawler_admin`) | `POST /api/crawler/global/start`, `POST /api/crawler/global/stop` | `X-Crawler-Admin-Secret: <CRAWLER_ADMIN_SECRET>`; 503 if secret unset, 401 if missing/wrong |
| Bearer JWT (`get_current_user`: HS256, `JWT_SECRET`) + project ownership (`require_project_owner`) | `/api/crawler/audit/*` | `Authorization: Bearer <jwt>`; 401 missing/invalid/unknown user; 403 not project owner; 404 project/crawl missing |
| Debug gate (`DEBUG` and `ENABLE_DEV_FIXTURES`) | `POST /api/dev/fixtures/site-audit` | No header; route only registered and active when both settings true, else 404/not present |

### 8.1 System and crawler-info endpoints (`backend/main.py`)

| Method & path | Auth | Request | Response | Error behaviour |
| --- | --- | --- | --- | --- |
| `GET /health` | Public | — | `{"status": "ok" \| "degraded", "database": {...}}`; `database` is `database_health()` payload (`ok`, `store` `"memory"`/`"postgres"`, `project_ref`, optional `detail`, plus DB name/user from ping when postgres) | Health route itself does not raise; DB failures are captured into `degraded` payload. |
| `GET /health/db` | Public | — | `database_health()` payload | Same as above. |
| `GET /crawler` | Public | — | `text/html` info page for `SEOPlatformBot` (user-agent string, robots token, link to `/crawler/site-audit`) | — |
| `GET /crawler/site-audit` | Public | — | `text/html` info page for `SEOPlatformSiteAudit` (user-agent, robots token, default speed statement) | — |

### 8.2 Global crawler endpoints (`backend/features/global_crawler/routes.py`, prefix `/api/crawler/global`, tag `Global Crawler`)

| Method & path | Auth | Request | Response | Errors |
| --- | --- | --- | --- | --- |
| `GET /status` | Public | — | `GlobalCrawler.status()`: `crawler` (`"SEOPlatformBot"`), `user_agent`, `running`, `started_at` (ISO or null), `run_id`, `urls_crawled`, `urls_failed`, `urls_skipped`, `urls_blocked`, `queue_pending`, `last_error`, `index` (store stats counts) | — |
| `POST /start` | Admin secret | JSON `GlobalStartRequest`: `seeds: list[str]` (default `[]`; empty → `GLOBAL_SEED_URLS`), `max_urls: int \| null` (`1..10000`), `render_js: bool = false` | Result of `GlobalCrawler.start(...)`: usually `status()` payload (or `{"status": "idle", "message": "No seed URLs or due recrawls were available.", "seeds": []}` when nothing to crawl). Starts background task, so response may show `running: true` with counters already progressing. | 401 bad/missing secret; 503 `CRAWLER_ADMIN_SECRET` not configured; 422 validation bounds; 500 store/engine errors before task creation |
| `GET /queue` | Public | Query `limit: int = 100` | `{"queue": [{id, url, priority, depth, status, source_crawler}, ...], "count": len(items)}` where `url` = `normalized_url`, taken from `list_queue("global")` first `limit` items (sorted by `-priority, created_at`) | 422 if `limit` not int |
| `GET /stats` | Public | — | Store stats (`domains`, `websites`, `urls`, `pages`, `links`, `queue`, `history`, `snapshots`) merged with `crawler`, `run_id`, `urls_crawled_this_run`, `urls_failed_this_run`, `urls_skipped_this_run`, `urls_blocked_this_run`, `running` | — |
| `POST /stop` | Admin secret | No body | `await stop()` then `status()` payload | 401/503 as `/start` |

**Example: start global crawl**

```bash
curl -X POST http://localhost:8000/api/crawler/global/start \
  -H "Content-Type: application/json" \
  -H "X-Crawler-Admin-Secret: <your-admin-secret>" \
  -d '{"seeds": ["https://example.com/"], "max_urls": 50, "render_js": false}'
```

**Example: inspect queue and stats**

```bash
curl "http://localhost:8000/api/crawler/global/queue?limit=20"
curl http://localhost:8000/api/crawler/global/stats
```

**Example error responses (from `require_crawler_admin`)**

- `503 {"detail": "Global crawler start is disabled until CRAWLER_ADMIN_SECRET is configured"}` when secret is empty.
- `401 {"detail": "Crawler admin secret required"}` when header missing or mismatch.

### 8.3 Site Audit crawler endpoints (`backend/features/site_audit/routes.py`, prefix `/api/crawler/audit`, tag `Site Audit Crawler`)

| Method & path | Auth | Request | Response | Errors |
| --- | --- | --- | --- | --- |
| `POST /start` | JWT + owner of `project_id` | JSON `AuditStartRequest`: `project_id: str` (required), `url: str` (required), `max_urls: int \| null` (1..10000), `concurrency: int \| null` (1..10), `urls_per_minute: float \| null` (1..600), `max_depth: int \| null` (0..50), `include_subdomains: bool = false`, `render_js: bool = false` | `{"crawl_id": str, "status": crawl.status, "start_url": crawl.start_url}`; background task starts and returns immediately (status normally `"queued"`) | 401 bad/missing JWT; 403 not project owner; 404 project missing; 400 `detail` from `ValueError` (invalid URL or missing hostname); 422 body validation |
| `GET /{crawl_id}/status` | JWT + owner of crawl's project (`_owned_crawl`) | — | `{"crawl_id", "status", "start_url", "urls_crawled", "urls_discovered", "progress_percent", "error", "started_at", "finished_at"}` | 401; 403; 404 `Crawl not found` |
| `GET /{crawl_id}/results` | JWT + owner | — | `{"crawl_id", "count", "results"}` where results are `audit_results` rows (each includes `payload`) with `apply_crawl_wide_issues` re-applied | 401; 403; 404 |
| `GET /project/{project_id}/history` | JWT + `require_project_owner` | — | `{"project_id", "count", "crawls"}` where crawls = `list_project_crawls(project_id)` newest first (memory sorts descending by `created_at`; Postgres `ORDER BY created_at DESC`) | 401; 403; 404 project missing |
| `POST /{crawl_id}/cancel` | JWT + owner | — | `{"crawl_id", "status"}`; status may be `"cancelling"` or existing terminal status; cancel event causes workers to stop and final status `"cancelled"` | 401; 403; 404 |

**Example: start a Site Audit crawl**

```bash
curl -X POST http://localhost:8000/api/crawler/audit/start \
  -H "Authorization: Bearer <jwt>" \
  -H "Content-Type: application/json" \
  -d '{"project_id": "<project-uuid>", "url": "https://example.com/", "max_urls": 100, "concurrency": 2, "urls_per_minute": 30, "max_depth": 3, "include_subdomains": false, "render_js": false}'
```

**Example: poll status and results**

```bash
curl -H "Authorization: Bearer <jwt>" http://localhost:8000/api/crawler/audit/<crawl_id>/status
curl -H "Authorization: Bearer <jwt>" http://localhost:8000/api/crawler/audit/<crawl_id>/results
curl -H "Authorization: Bearer <jwt>" http://localhost:8000/api/crawler/audit/project/<project_id>/history
curl -X POST -H "Authorization: Bearer <jwt>" http://localhost:8000/api/crawler/audit/<crawl_id>/cancel
```

**Example result row shape (from `serialize_outcome` + `issues_for_outcome`)**

```json
{
  "id": "<uuid or generated id>",
  "project_crawl_id": "<crawl-id>",
  "normalized_url": "https://example.com/",
  "http_status": 200,
  "title": "Example Home",
  "meta_description": "Home page",
  "canonical_url": "https://example.com/",
  "payload": {
    "url": "https://example.com/",
    "final_url": "https://example.com/",
    "http_status": 200,
    "redirect_chain": [],
    "canonical_url": "https://example.com/",
    "title": "Example Home",
    "meta_description": "Home page",
    "headings": {"h1": ["Welcome"], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
    "images": [{"src": "https://example.com/logo.png", "alt": "Logo"}],
    "internal_links": ["https://example.com/about"],
    "external_links": [],
    "content_hash": "<sha256 hex>",
    "reused": false,
    "changed": true,
    "rendered": false,
    "status": "fetched_successfully",
    "error": null,
    "issues": [],
    "broken_links": []
  }
}
```

(Field names/values are illustrative; actual values come from the crawl. `id` and server-added timestamps depend on store.)

### 8.4 Site Audit feature health (`backend/features/site_audit/routes.py`, prefix `/api/v1/site-audit`, tag `Site Audit`)

| Method & path | Auth | Response |
| --- | --- | --- |
| `GET /health` | Public | `{"feature": "site-audit", "status": "ok"}` |

### 8.5 Development fixtures endpoint (conditional, `backend/main.py`)

| Method & path | Auth / gate | Request | Response |
| --- | --- | --- | --- |
| `POST /api/dev/fixtures/site-audit` | Registered only when `settings.DEBUG` and `settings.ENABLE_DEV_FIXTURES` are both true; handler rechecks the same condition and raises 404 otherwise | No body | `{"user_id", "project_id", "root_url", "access_token", "note"}` from `seed_site_audit_fixture` |

Example:

```bash
curl -X POST http://localhost:8000/api/dev/fixtures/site-audit
```

### 8.6 OpenAPI docs

FastAPI's default docs (`/docs`, `/openapi.json`) are enabled implicitly (no `docs_url=None` passed to `FastAPI`). The OpenAPI schema will show request models and route summaries from the code.

---

## 9. Security and Reliability

### 9.1 Entry-point protection

| Area | Current control | Gaps / notes |
| --- | --- | --- |
| Global crawler start/stop | `require_crawler_admin`: requires `CRAWLER_ADMIN_SECRET` configured (503 otherwise) and matching `X-Crawler-Admin-Secret` header (constant-time `hmac.compare_digest`, 401 otherwise) | Static shared secret; no per-user identity/audit trail; docstring labels it a temporary development control. Global read endpoints (`status`, `queue`, `stats`) are public and expose crawled URLs/queue state. |
| Site Audit start/status/results/history/cancel | Bearer JWT (`HS256`, `JWT_SECRET`, `sub` + `exp`), user must exist in `users`, then `require_project_owner` checks `project.owner_id == user.id`; crawl-status/results/cancel also check crawl belongs to an owned project via `_owned_crawl` | No real login/signup (auth feature is stub); tokens are minted only by `create_access_token` (used by dev fixture and tests); no revocation/refresh; default secret `"change-me-in-production"` is rejected only when `DEBUG=false`; if `DEBUG=true` the app accepts placeholder/default JWT secret. |
| Dev fixtures | Route registered only when `DEBUG=true` **and** `ENABLE_DEV_FIXTURES=true`; handler repeats the check | If enabled in a reachable environment it creates users/projects and returns a valid JWT to any caller. Keep disabled outside local development. |
| Health endpoints | Public | `database_health()` on failure returns `detail: str(exc)` — could reveal database connectivity details/error text publicly. Project ref is intentionally exposed (`project_ref_from_settings`). |
| CORS | `CORSMiddleware` allows configured origins (`CORS_ORIGINS`, default `http://localhost:5173`), credentials, all methods/headers | `allow_origins` is explicit (comma-separated env), not `*` by default. |
| Rate limiting / abuse | None for inbound APIs (`shared/security/rate_limit.py` is a `NotImplementedError` stub) | Public status/queue/stats and authenticated audit start can be called without rate limits; outbound crawling is rate-limited only. |

### 9.2 SSRF / network security controls (defense in depth)

1. **URL normalization** (`normalize_url`) allows only `http`/`https`, rejects embedded credentials, rejects ports other than 80/443, rejects `javascript:`/`ftp:`/`file:`/`data:` etc., and strips fragments/tracking params.
2. **Pre-request target validation** (`validate_public_target`):
   - blocks hostnames: `localhost`, `localhost.localdomain`, `metadata`, `metadata.google.internal`, `metadata.google.com`, `instance-data`, `kubernetes`, `kubernetes.default`, `kubernetes.default.svc`;
   - blocks suffixes: `.localhost`, `.local`, `.internal`, `.intranet`, `.corp`, `.home`, `.lan`, `.localdomain`;
   - blocks explicit IP literals that are not public;
   - resolves hostnames and rejects if **any** resolved address is non-public (private, loopback, link-local, multicast, reserved, unspecified, metadata IPs, not globally routable; IPv4-mapped IPv6 evaluated as IPv4).
3. **SafeTransport** (`HttpFetcher`) validates the request URL before and after transport handling.
4. **DHCP/DNS rebinding mitigation (`PinningNetworkBackend`)**: resolves immediately before TCP connect, validates all addresses, connects only to a validated public IP, re-checks peer address from socket extra info, blocks Unix domain sockets. Original hostname remains in the URL for Host header/TLS SNI. This uses private attributes `transport._pool._network_backend` and `httpcore._backends.auto.AutoBackend`, so it is coupled to httpx/httpcore internals.
5. **Manual redirect validation**: every redirect `Location` is resolved and normalized, then validated before the next request; loop detection and redirect count cap (`FETCH_MAX_REDIRECTS`); unsafe redirect target produces `blocked_reason="ssrf_blocked"` or `"invalid_redirect"`/`"redirect_loop"`/`"too_many_redirects"`.
6. **Rendering isolation (`PageRenderer`)**: initial URL, every Playwright request via `page.route("**/*")` (data/blob/about allowed), and final URL are validated; blocked subresources are aborted. Context uses `ignore_https_errors=False`, `bypass_csp=False`, `java_script_enabled=True`.
7. **Fetch restrictions**: `trust_env=False` (ignores proxy env vars), manual redirects, connect/read/write/pool timeouts from settings, streaming byte limit (5 MB page/robots/sitemap, 2 MB assets) with truncation flagged as error, content-type allow lists per purpose, executable/PDF/audio/video/zip content hints blocked for pages, asset content-type filter rejects executable hints, robots/sitemap/asset cache stored in memory only.
8. **Failure mapping**: SSRF blocks become `blocked_by_ssrf` outcomes / `ssrf_blocked` fetch results; they are not counted as successful crawls (`tests/test_crawler_regressions.py::test_ssrf_blocked_url_is_not_counted_as_success`).

**Residual SSRF considerations visible in code:**
- `MappingFetcher` (tests only) validates targets with `validate_public_target`; the real fetcher uses both `SafeTransport` and pinned backend.
- `PageRenderer` relies on Playwright route interception; if Playwright's request interception misses a protocol/redirect edge case, browser-level network is not further restricted by an OS sandbox in code.
- DNS resolution is performed at validation time and again at connect time (pinned); the HTTP Host/SNI uses the hostname, and the TCP connect uses the validated IP. Certificate verification stays enabled (`verify=True` default in `build_pinned_transport`, Playwright `ignore_https_errors=False`).

### 9.3 Crawler politeness / robots compliance

- Both crawlers use distinct user agents and robots tokens (`SEOPlatformBot` for global, `SEOPlatformSiteAudit` for Site Audit) and publish info pages at `/crawler` and `/crawler/site-audit`.
- Robots rules are evaluated before every page crawl, and for assets before fetching them; redirects to disallowed paths are not re-checked against robots (robots is checked on the original URL only), which is a notable nuance: the engine checks robots for the normalized URL before fetch, and fetcher follows redirects without re-evaluating robots for the final URL.
- `robots_unavailable` (5xx/timeouts/HTML robots/invalid) is treated as "do not crawl now" and is retryable in the global queue; 4xx robots means allow all; valid robots with no matching group allows.
- `Crawl-delay` from the matching group is honored together with configured rate; adaptive backoff increases delays on 429/4xx/5xx/network errors up to 32×.
- Retries of failed global queue items limited by `FAILED_URL_MAX_RETRIES=3`; HTTP-level retries limited to 3 (4 attempts) with exponential backoff and numeric `Retry-After`.
- Site Audit default rate is 30 URLs/minute, concurrency 2, max 500 URLs; values are user-overridable within route bounds (`urls_per_minute` 1..600, `concurrency` 1..10, `max_urls` 1..10000, `max_depth` 0..50).

### 9.4 Secrets and configuration safety

- `config.py` loads `backend/.env` if present. `.env.example` documents placeholder values only. The actual `backend/.env` exists in the workspace and was intentionally not reproduced here.
- `validate_runtime_settings()` blocks placeholder JWT secrets only when `DEBUG` is false. It does not validate `CRAWLER_ADMIN_SECRET`, `DATABASE_URL`, `SUPABASE_*`, or JWT secret length/entropy.
- `USE_MEMORY_STORE` default is false; production startup does **not** silently fall back to in-memory storage (`init_store` raises `StoreInitError`; covered by `test_production_init_store_does_not_fall_back_to_memory`).
- Store initialization requires `urls` table; if migrations were never applied, startup fails with clear error.

### 9.5 Reliability and failure handling

| Concern | Behavior |
| --- | --- |
| Timeouts | `httpx.Timeout(connect=FETCH_CONNECT_TIMEOUT (10s), read/write=FETCH_READ_TIMEOUT (20s), pool=connect)`; Playwright navigation `RENDER_TIMEOUT_MS` (15000 ms). |
| Oversized responses | Streamed and truncated at limit; `truncated=True`, `error="response_too_large"` → crawl outcome `failed`. |
| Redirect issues | Loop detection; max redirect cap; missing/invalid location errors; non-public redirect targets blocked. |
| Retries | HTTP-level for `{429,500,502,503,504}` and timeout/network errors with exponential backoff and numeric `Retry-After`; queue-level retries for `failed`/`robots_unavailable`/`retrying` and unexpected loop exceptions up to `FAILED_URL_MAX_RETRIES`. |
| Idempotency / dedup | `urls.normalized_url` unique; queue unique `(queue_name, normalized_url, queue_scope)`; page upsert by `url_id`; link upsert `(source_url, target_url)`; memory store equivalent in-memory checks. |
| Crash recovery | Global crawler resets `in_progress` queue items to `pending` at next `start()` (`test_global_crawler_resumes_in_progress_queue_items`). Site Audit crawls in `running`/`queued` state are **not** auto-resumed on restart; background `asyncio` tasks live in-process only. |
| Cancellation | Site Audit cancel event checked by workers and honored before final status update (`completed` vs `cancelled`); global stop sets flag and awaits loop exit. |
| Data consistency | Each Postgres store call is its own transaction; multi-step crawl persistence is not atomic, so a crash between steps can leave partial state (e.g., URL row without page row). |
| Background task tracking | `SiteAuditCrawler.tasks` and `cancel_flags` entries are never removed after completion — minor per-crawl memory growth in long-running processes. |
| Shared background loop | `GlobalCrawler.start` returns current status if already running (does not queue a second start request's seeds unless seeds were registered before the `if self.running` check — note: seeds are registered before the already-running check, so they are enqueued). |
| Logging | Only `robots.py` uses `logging` (warning for non-cacheable robots fetch states); other modules do not emit structured logs. Errors surfaced via `last_error`, queue status, crawl `error` column. |
| Health semantics | `/health` reports `degraded` if `database_health()` `ok` is false; in memory mode `ok=true` with `"store":"memory"` (health does not actually ping Postgres). |

### 9.6 Scope / abuse considerations

- Site Audit route bounds cap `max_urls` (10,000), `concurrency` (10), `urls_per_minute` (600), `max_depth` (50); project ownership required.
- Global `max_urls` request field bounded 1..10,000, but with `max_urls=None` the loop is continuous (`(None, ...)`): in continuous mode `_next_item` triggers due recrawls when queue is empty and sleeps 5 s while polling. Global endpoints other than start/stop are unauthenticated.
- Raw HTML is stored in `pages.html` and audit `payload` JSON; no retention/expiry or content redaction logic exists.
- No network egress firewall is defined in the repository; SSRF protection is implemented in application code only.

---

## 10. Testing and QA

### 10.1 Configuration and how to run

- `pytest.ini` (repo root):
  - `pythonpath = backend` (lets tests import `config`, `main`, `features.*`, `shared.*` without installation)
  - `testpaths = tests`
  - `asyncio_mode = auto`
  - `filterwarnings = ignore::DeprecationWarning`
- Command used for verification from the repository root (Windows):
  `.venv\Scripts\python.exe -m pytest -q`
- `tests/conftest.py` sets environment **before** importing application modules:
  - `USE_MEMORY_STORE=true`, `DEBUG=true`, `ENABLE_DEV_FIXTURES=true`
  - `JWT_SECRET` defaults to a test-only value if unset; `CRAWLER_ADMIN_SECRET` defaults to a test-only value if unset
  - `PUBLIC_RESOLVER` returns `["1.1.1.1"]` for any hostname
  - `DisabledRenderer` is installed globally per test unless a test overrides it (keeps tests off Chromium)
  - autouse fixture `isolated_crawler_runtime` resets runtime/global crawler/site audit crawler before and after each test
  - fixtures: `store`, `example_site` (robots.txt, sitemap.xml, example.com pages, other.test pages), `mapping_fetcher` (installs `MappingFetcher` for both `"global"` and `"audit"` fetcher kinds), `seeded_project` (users `user-1`, `user-2`; project `project-1` owned by user-1), `auth_header`, `other_auth_header`, `client` (FastAPI `TestClient` with lifespan).

### 10.2 Latest verified test run (2026-12-23)

Command: `.venv\Scripts\python.exe -m pytest -q` (and `-rs --tb=no` / `--tb=short` for details).

**Collected:** 82 tests across 19 test files.  
**Result:** `1 failed, 77 passed, 4 skipped, 1 warning`.

- **Passed (77):** all crawler, parser, robots, scheduler, safety, DNS pinning, assets, cancellation, fetcher, data reuse, global crawler, site audit, URL normalizer tests, plus the 6 PostgreSQL integration tests (their skip condition was **not** triggered because the configured environment points at the expected Supabase project). The 6 integration tests exercised real `PostgresStore` and `connection.ping_sync()` against that configured database.
- **Skipped (4):** placeholders `tests/test_auth.py`, `tests/test_crawler.py`, `tests/test_database.py`, `tests/test_projects.py` (each explicitly skipped with "… tests are not implemented yet").
- **Failed (1):** `tests/test_renderer.py::test_playwright_executes_javascript_and_extracts_links`.
  - Error: `playwright._impl._errors.Error: BrowserType.launch: Executable doesn't exist at C:\Users\devops-ops2\AppData\Local\ms-playwright\chromium_headless_shell-1260\chrome-headless-shell-win64\chrome-headless-shell.exe`
  - Meaning: the Playwright Python package is installed but the Chromium browser binary is not downloaded in this environment. The test failure is an environment/browser-install issue, not a Python assertion failure in crawler logic.
  - Suggested remediation (not run as part of documentation): `playwright install chromium` (or `playwright install`), then re-run.
- **Warning (1):** `StarletteDeprecationWarning` from `fastapi/testclient.py` about using `httpx` with `starlette.testclient` (dependency deprecation notice).

### 10.3 Test inventory (collected items per file)

| Test file | Collected | What it verifies |
| --- | --- | --- |
| `tests/test_assets.py` | 2 | Asset content-type allow list rejects executables; `AssetCache` stores validators (`ETag`/`Last-Modified`) and produces conditional headers. |
| `tests/test_auth.py` | 1 (skipped) | Placeholder. |
| `tests/test_cancellation.py` | 2 | Site Audit cancel stops crawl; global crawler resets `in_progress` queue items to `pending` on next start. |
| `tests/test_crawler.py` | 1 (skipped) | Placeholder. |
| `tests/test_crawler_regressions.py` | 22 (includes parametrization) | SSRF-blocked, robots-denied, and HTTP-failure URLs are not counted as success; successful fetch counts; robots fetch states (parametrized); robots fetch failure is retrying not success; malformed HTML robots invalid; valid robots still enforced; consecutive runs reset counters; queue dedup for pending and reschedule of completed; concurrent enqueue does not duplicate; `merge_url_record` preserves crawled status; MemoryStore URL fields; global start requires admin secret; production rejects placeholder JWT; production `init_store` does not fall back to memory; dev fixture + Site Audit end-to-end. |
| `tests/test_data_reuse.py` | 4 | Content hash detects changes; fresh pages reusable; error pages not reused; recrawl interval shorter for important pages. |
| `tests/test_database.py` | 1 (skipped) | Placeholder. |
| `tests/test_dns_pinning.py` | 5 | IPv6 public/private classification; mixed DNS answers rejected; connection pinned to validated public IP; DNS rebinding to private IP blocked at connect; literal private IP connect blocked. |
| `tests/test_fetcher.py` | 4 | HTTP fetch HTML + redirect; redirect to private IP rejected; executable content types rejected; redirect limit enforced. |
| `tests/test_global_crawler.py` | 4 | Priority ordering; global crawl discovers internal/external links and domains; fresh page reuse; global endpoints `start`/`status`/`queue`/`stats`. |
| `tests/test_parser.py` | 4 | Metadata/links/images extraction; nofollow skip and external split; stylesheets/scripts; sitemap and sitemap index parsing. |
| `tests/test_postgres_integration.py` | 6 | Configured app points at expected Supabase project; sync ping/transaction on Windows; `PostgresStore` URL queries/fields; Postgres queue dedup/recrawl; data survives new store instance; expected crawler tables exist. Skipped automatically unless `DATABASE_URL`/`SUPABASE_URL` reference that expected project. |
| `tests/test_projects.py` | 1 (skipped) | Placeholder. |
| `tests/test_renderer.py` | 5 | JS shell detection; private navigation blocked; fake renderer; real Playwright executes JS and extracts links (currently failing due missing browser binary); private subresource rejected. |
| `tests/test_robots.py` | 4 | Specific agent rules override wildcard; wildcard used when agent missing; empty Disallow allows all; missing robots allows and server error is temporary. |
| `tests/test_safety.py` | 5 | Public/private IP classification; blocked hostnames; private literal/localhost rejected; private DNS answers rejected; public DNS answers accepted. |
| `tests/test_scheduler.py` | 2 | Crawl-delay/rate limit choose strictest interval; error responses increase backoff multiplier. |
| `tests/test_site_audit.py` | 3 | Site Audit stays in scope and records page data; reuses shared public page data; audit endpoints require auth and project ownership (401/403/200 status/results/cancel). |
| `tests/test_url_normalizer.py` | 6 | Relative resolution + fragment removal; query sorting/tracking removal; rejects non-http and credentials; rejects non-standard ports; duplicate URLs share fingerprint; homepage/host helpers. |

### 10.4 Test design strengths and QA gaps visible from the suite

**Strengths**

- Tests are predominantly deterministic and offline: `MappingFetcher` + `MemoryStore` + `DisabledRenderer`; no live web fetches required for unit/integration-style tests.
- Security-focused regression tests exist for SSRF, DNS rebinding, private redirects, robots failure semantics, production placeholder secrets, memory-store fallback prevention, and admin secret gating.
- Database parity/persistence is tested through optional real PostgreSQL integration tests that cleanly skip when not pointed at the intended database.
- Test fixture isolation resets global singletons (`reset_runtime`, `reset_global_crawler`, `reset_site_audit_crawler`).

**Gaps / limitations**

- One test depends on a locally installed Playwright Chromium binary; it fails on environments where `playwright install` has not been run. It is not marked skip-if-browser-missing.
- Placeholder test files (`test_auth`, `test_crawler`, `test_database`, `test_projects`) cover none of those areas.
- No frontend tests were inspected or run as part of this crawler documentation.
- From the test inventory, there are no dedicated tests for: `global /stop`, admin secret 503 path (secret unset), `AuditStartRequest` validation bounds, `discover_sitemap_page_urls` failure/redirect branches end-to-end with `HttpFetcher`, robots cache TTL behavior, asset 304 conditional-refetch flow through `HttpFetcher`, or `PostgresStore` payload persistence gaps noted in Section 7.
- No coverage measurement configuration (e.g., `coverage`/`pytest-cov`) is present in `pytest.ini` or `requirements.txt`.
- Tests use `DEBUG=true` and `USE_MEMORY_STORE=true`, so production-path configuration validation is tested only through dedicated unit tests (`validate_runtime_settings`, `init_store` no-fallback).

---

## 11. Mermaid Diagrams

### 11.1 Component architecture

```mermaid
flowchart LR
    subgraph Client
        U[API caller / TestClient]
        DEV[Dev fixture client]
    end

    subgraph FastAPI["FastAPI app (backend/main.py)"]
        MAIN[lifespan + CORS + health + info pages]
        GR[features/global_crawler/routes.py<br/>/api/crawler/global/*]
        AR[features/site_audit/routes.py<br/>/api/crawler/audit/*]
        HR[features/site_audit/routes.py<br/>/api/v1/site-audit/health]
        FIX[POST /api/dev/fixtures/site-audit<br/>only DEBUG + ENABLE_DEV_FIXTURES]
    end

    subgraph Features
        GC[GlobalCrawler]
        IDX[indexer.py]
        PRI[priority.py]
        SAC[SiteAuditCrawler]
        AUD[audit_results.py]
        FIXS[shared/dev_fixtures.py]
    end

    subgraph Engine["shared/crawler"]
        ENG[SharedCrawlEngine<br/>crawl_manager.py]
        SCH[DomainScheduler<br/>scheduler.py]
        ROB[RobotsClient + RobotsCache<br/>robots.py]
        FETCH[HttpFetcher / MappingFetcher<br/>fetcher.py]
        SAFE[SafeTransport + safety.py]
        PIN[PinningNetworkBackend<br/>pinned_transport.py]
        REND[PageRenderer / FakeRenderer<br/>renderer.py]
        PARSE[parser.py]
        DISC[url_discovery.py]
        NORM[url_normalizer.py]
        REUSE[data_reuse.py]
        ASSETS[AssetCache + assets.py]
        MODELS[models.py / statuses.py]
        RUNTIME[runtime.py]
    end

    subgraph Storage
        STORE[CrawlStore Protocol<br/>MemoryStore / PostgresStore]
        PG[(PostgreSQL / Supabase)]
    end

    U --> MAIN
    U --> GR
    U --> AR
    U --> HR
    DEV --> FIX
    FIX --> FIXS --> STORE
    GR --> GC
    GC --> IDX
    IDX --> PRI
    GC --> ENG
    AR --> SAC
    SAC --> AUD
    SAC --> ENG
    GC --> RUNTIME
    SAC --> RUNTIME
    RUNTIME --> FETCH
    RUNTIME --> REND
    ENG --> SCH
    ENG --> ROB
    ENG --> FETCH
    ENG --> REND
    ENG --> PARSE
    ENG --> DISC
    ENG --> NORM
    ENG --> REUSE
    ENG --> ASSETS
    ENG --> STORE
    ROB --> FETCH
    FETCH --> SAFE --> PIN
    FETCH --> ASSETS
    STORE --> PG
```

### 11.2 Single URL crawl decision flow (`SharedCrawlEngine.crawl_url`)

```mermaid
flowchart TD
    A[crawl_url url, depth] --> B{normalize_url}
    B -- None --> B1[skipped invalid_url<br/>record history] --> Z[return outcome]
    B -- ok --> C{depth > max_depth?}
    C -- yes --> C1[skipped max_depth<br/>record history] --> Z
    C -- no --> D{scope_allows?}
    D -- no --> D1[skipped out_of_scope<br/>record history] --> Z
    D -- yes --> E{validate_public_target}
    E -- blocked --> E1[blocked_by_ssrf<br/>record history] --> Z
    E -- ok --> F[robots.allowed]
    F -- temporarily_unavailable --> F1[robots_unavailable<br/>record history] --> Z
    F -- disallowed --> F2[blocked_by_robots<br/>record history] --> Z
    F -- allowed --> G{allow_reuse and<br/>should_reuse_page?}
    G -- yes --> G1[re-parse stored HTML<br/>discover links<br/>reused=True<br/>record history] --> Z
    G -- no --> H[scheduler.acquire host, crawl_delay]
    H --> I[fetcher.fetch purpose=page]
    I --> J[scheduler.release status, retry_after]
    J --> K{fetch_result is None?}
    K -- yes --> K1[failed fetch_failed<br/>record history] --> Z
    K -- no --> L{blocked_reason?}
    L -- ssrf_blocked --> L1[blocked_by_ssrf<br/>record history] --> Z
    L -- other --> L2[skipped<br/>record history] --> Z
    L -- none --> M{should render?<br/>render_js or html_needs_render<br/>and status < 400}
    M -- yes --> M1[renderer.render<br/>replace result if ok and content]
    M -- no --> N[compute page hash]
    M1 --> N
    N --> O{html and status < 400 and<br/>html content type?}
    O -- yes --> O1[parse_html<br/>discover_from_page<br/>_cache_page_assets if enabled]
    O -- no --> P[changed = detect_content_change]
    O1 --> P
    P --> Q[status = fetched_successfully<br/>failed if error or status >= 400]
    Q --> R[_persist_page]
    R --> S[_record_history]
    S --> Z
```

### 11.3 Global crawler sequence

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as /api/crawler/global/start
    participant A as require_crawler_admin
    participant G as GlobalCrawler
    participant S as CrawlStore
    participant I as indexer
    participant E as SharedCrawlEngine
    participant F as HttpFetcher

    C->>R: POST {"seeds", "max_urls", "render_js"}
    R->>A: verify X-Crawler-Admin-Secret
    A-->>R: ok (401/503 on failure)
    R->>G: start(seeds, max_urls, render_js)
    G->>S: list_queue(global, in_progress)
    G->>S: update_queue_item(item, pending)
    loop each seed
        G->>I: register_discovered_url(url, depth=0, is_seed=True, recrawl=True)
        I->>S: upsert_domain / upsert_website / upsert_url / enqueue(global)
        G->>G: _discover_seed_sitemaps(seed)
        G->>F: fetch robots.txt & sitemaps (via discover_sitemap_page_urls)
        G->>I: register_discovered_url(page_url, depth=1)
        I->>S: enqueue(global)
    end
    alt nothing to crawl
        G-->>R: {"status": "idle", "message": ...}
    else start run
        G->>G: run_id++, running=True, counters=0
        G-->>R: status() (background task created)
        loop while running and not stopped and under max_urls
            G->>S: list_queue(global, pending + retrying)
            G->>G: sort by -priority, created_at
            G->>S: update_queue_item(item, in_progress)
            G->>E: crawl_url(url, depth)
            E->>S: get_page_by_url / upserts / history
            E-->>G: CrawlOutcome
            G->>I: index_outcome(store, outcome, depth)
            I->>S: update urls / enqueue discovered & external
            G->>S: update_queue_item(item, done|retrying|skipped|failed)
        end
        G->>G: finally running=False
    end
```

### 11.4 Site Audit sequence

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as /api/crawler/audit/*
    participant Auth as get_current_user + require_project_owner
    participant S as CrawlStore
    participant A as SiteAuditCrawler
    participant E as SharedCrawlEngine
    participant AR as audit_results

    C->>R: POST /start {project_id, url, options}
    R->>Auth: validate Bearer JWT + project ownership
    Auth-->>R: user + project (401/403/404 on failure)
    R->>A: start(project_id, start_url, options)
    A->>S: create_project_crawl(status=queued)
    A->>A: create cancel Event; create background task run(crawl_id)
    A-->>R: crawl row
    R-->>C: {"crawl_id", "status": "queued", "start_url"}

    par background run(crawl_id)
        A->>S: update_project_crawl(status=running, started_at)
        A->>A: enqueue start_url depth 0
        A->>A: _discover_sitemaps -> enqueue sitemap URLs depth 1
        loop workers = max(1, concurrency)
            A->>A: pop queue or exit when empty & in_flight=0
            A->>E: crawl_url(current, depth, allow_reuse=True)
            E->>S: shared urls/pages/links/snapshots/history
            E-->>A: CrawlOutcome
            A->>AR: save_audit_result(store, crawl_id, outcome)
            AR->>S: upsert_project_crawl_url + add_audit_result
            A->>A: enqueue outcome.discovered_urls at depth+1 (scope/seen/cap)
            A->>S: update_project_crawl(urls_crawled, urls_discovered)
        end
        A->>S: list_audit_results(crawl_id)
        A->>A: apply_crawl_wide_issues(results)
        A->>S: update_project_crawl(status=completed|cancelled, finished_at)
    and polling
        C->>R: GET /{crawl_id}/status
        R->>Auth: JWT + crawl project ownership
        R->>S: get_project_crawl
        R-->>C: status, urls_crawled, urls_discovered, progress_percent
    end
```

### 11.5 Global queue item state machine

```mermaid
stateDiagram-v2
    [*] --> pending: enqueue / register_discovered_url / recrawl
    pending --> in_progress: GlobalCrawler._run_loop picks item
    in_progress --> done: fetched_successfully
    in_progress --> retrying: failed / robots_unavailable / retrying AND retry_count < MAX
    in_progress --> skipped: skipped
    in_progress --> failed: non-retryable OR retries exhausted
    retrying --> in_progress: next loop iteration
    in_progress --> pending: exception with retry_count < MAX (retry_count+1)
    in_progress --> failed: exception OR retries exhausted
    in_progress --> pending: startup _resume_interrupted
    done --> pending: recrawl=True
    failed --> pending: recrawl=True (retry_count=0)
    skipped --> pending: recrawl=True (retry_count=0)
    done --> [*]
    failed --> [*]
    skipped --> [*]
```

### 11.6 Site Audit crawl status machine

```mermaid
stateDiagram-v2
    [*] --> queued: create_project_crawl
    queued --> running: run() starts
    running --> cancelling: cancel() sets event + status
    cancelling --> cancelled: workers exit
    running --> cancelled: cancel event detected before completion
    running --> completed: workers finish
    running --> failed: unhandled exception
    queued --> failed: unhandled exception
    completed --> [*]
    cancelled --> [*]
    failed --> [*]
```

### 11.7 Core crawl and storage flow

```mermaid
flowchart LR
    Seed[Seed URL / sitemap] --> Norm[normalize_url]
    Norm --> Queue[crawl_queue / local queue]
    Queue --> Engine[SharedCrawlEngine]
    Engine --> Robots[robots.txt policy]
    Engine --> Reuse[pages lookup + should_reuse_page]
    Engine --> Http[HttpFetcher]
    Http --> Cache[AssetCache]
    Http --> Parse[BeautifulSoup parse]
    Parse --> Links[discover_from_page]
    Parse --> Audit[serialize_outcome + issues]
    Links --> Reg[urls registry + crawl_queue]
    Engine --> Persist[urls / pages / links / snapshots / history]
    Persist --> PG[(PostgreSQL)]
    Engine --> Project[project_crawl_urls / audit_results]
    Project --> PG
```

---

## 12. Future Improvements

Everything in this section is a **recommendation** and is **not implemented** in the current code unless explicitly described as existing. Items are grouped by area and ordered by likely impact.

### 12.1 Security and access control

1. **Replace the shared-secret admin gate for global crawler start/stop** with authenticated user/role authorization (e.g., admin role in JWT) once real auth exists; keep `CRAWLER_ADMIN_SECRET` only as a local-development fallback.
2. **Protect or reduce exposure of read endpoints** (`/api/crawler/global/status`, `/queue`, `/stats`) or document that crawled URL data is public; consider authentication and rate limiting for all crawler endpoints.
3. **Implement inbound rate limiting** (the placeholder `shared/security/rate_limit.py`) especially for audit start and dev/debug routes.
4. **Stop exposing raw exception text in public `/health/db`**; return a generic status with detailed errors only in logs or protected diagnostics.
5. **Add database-level Row Level Security** (the `database/policies/` directory is empty) and least-privilege database roles, especially if Supabase client keys are ever used directly.
6. **Validate all secrets at startup** (`JWT_SECRET` length/entropy, `CRAWLER_ADMIN_SECRET` presence when global crawler is enabled, `DATABASE_URL` format) and never allow a placeholder JWT secret when `DEBUG` is false (already enforced) — consider enforcing in debug too for shared environments.
7. **Re-check robots.txt for redirect targets and the final URL** after redirects; currently robots is evaluated on the original normalized URL only.
8. **Respect HTML `<meta name="robots">` and `X-Robots-Tag`**: `robots_meta` is parsed and stored but does not affect indexing/audit issue generation yet.
9. **Browser sandbox hardening for Playwright rendering**: run Chromium with least privilege, consider containerized browser processes, and restrict network egress at infrastructure level in addition to route interception.
10. **Pin and monitor httpx/httpcore versions** because `build_pinned_transport` depends on private internals (`_pool._network_backend`, `httpcore._backends.auto.AutoBackend`); add a startup/self-test that asserts the backend was actually installed.

### 12.2 Data model and persistence

1. **Persist `project_crawl_urls.payload` in `PostgresStore.upsert_project_crawl_url`** and populate `url_id` / `audit_results.project_id` so audit rows link cleanly to shared `urls`/`projects` tables.
2. **Add a unique constraint or upsert semantics on `audit_results`** (e.g., `(project_crawl_id, normalized_url)`) if results should be idempotent; currently inserts always append.
3. **Wire `robots_cache` and `asset_cache` tables to code** (or drop them) so caches survive restarts and are shared across processes; currently both are in-memory only and `robots_cache` store methods are unused.
4. **Use or remove `global_crawler_runs` and `global_crawler_seeds`**; materialize run history and persisted seed configuration if operational visibility is desired.
5. **Adopt a migration runner** (Alembic or a small versioned SQL runner) instead of manual `psql \i`; update `tables_ready()` to verify all required tables/columns and fix the stale `database/schema.sql` reference to a non-existent `scripts/apply_schema.py`.
6. **Introduce connection pooling** (`psycopg_pool`) or async-friendly driver usage to avoid per-call connection setup; ensure multi-step crawl persistence can be grouped into transactions where atomicity matters.
7. **Populate denormalized/foreign-key columns** (`domains.url_count`, `websites.domain_id`, `urls.domain_id`, `urls.website_id`, `links.source_url_id`, `links.target_url_id`) or remove them if not intended.
8. **Add data retention and pruning** for `pages.html`, `page_snapshots`, `crawl_history`, `crawl_queue` terminal rows, and `audit_results`; no retention policy exists today.
9. **Store `source_crawler` in Postgres `links` inserts** (memory store already keeps it; Postgres INSERT does not include the column).
10. **Bring MemoryStore and PostgresStore to parity** (payload fields, queue update fields, validation) and add cross-backend contract tests.

### 12.3 Crawl engine correctness and scale

1. **Enforce or remove `GLOBAL_CONCURRENCY`**: policy exposes it, but `GlobalCrawler._run_loop` crawls sequentially. Either implement worker tasks like Site Audit or remove the misleading knob.
2. **Multi-process safe queue claiming**: with multiple app workers, `_next_item` + `update_queue_item(in_progress)` has no row locking (`FOR UPDATE SKIP LOCKED`) and could double-crawl items; use DB-level claims and leases/heartbeats.
3. **Recover interrupted Site Audit crawls** on startup and clean up completed `tasks`/`cancel_flags` entries; currently only global queue `in_progress` rows are resumed.
4. **Reduce queue memory churn**: Site Audit's local `queue.pop(0)` is O(n); use `collections.deque`. Global crawler loads full queue lists each iteration; add indexed/paginated dequeue queries.
5. **Clarify external link handling for the global crawler**: with `scope=None` when `stay_on_host` is unset, `discover_from_page` puts all links into the internal list and the `external_urls` path stays empty; `discover_external=True` therefore has little effect beyond the reuse branch. Define explicit depth/policy treatment for external links and domains.
6. **Apply depth limits when enqueueing global discovered URLs** (policy max depth is currently enforced at crawl time in `crawl_url`, so deep URLs can still occupy queue rows before being skipped).
7. **Check `robots.txt` fetch politeness** — robots.txt and sitemap fetches bypass `DomainScheduler` (only page fetch goes through scheduler); route all fetches through the scheduler for consistent crawl-delay behavior.
8. **Bound sitemap discovery work** (number of nested sitemaps, bytes, recursion) and handle sitemap fetch exceptions during `GlobalCrawler.start` so a failing seed sitemap does not raise an HTTP 500.
9. **Use conditional GET (`ETag`/`Last-Modified`) and cache validators for HTML pages**, not only assets; also respect `Cache-Control` for page recrawl cadence where appropriate.
10. **Honor `Crawl-delay` from robots per group cleanly for wildcard and multiple groups** and add conformance tests against well-known robots.txt edge cases (BOM handling, `%`-encoded paths, very long paths).
11. **Guard against giant DOM / regex pathological cases** in parser and robots matching; consider timeouts on parsing/rendering.
12. **Add crawl-level timeouts, max duration, and failure budgets** for Site Audit; currently a slow but non-failing crawl can run indefinitely as long as workers keep making progress.
13. **Improve progress accuracy**: `urls_discovered` in Site Audit is `len(seen)` (queued URLs only) and `urls_crawled` counts successful pages; decide how failures and sitemap-discovered URLs should count and expose separate counters.
14. **Refine crawl-wide issue detection**: broken internal links are only detected if the target appears in the same crawl result set; duplicate title thresholds are binary; add issue severities and more audit rules (missing canonical, redirect chains, meta robots noindex, slow responses, etc.) as future scope.

### 12.4 Observability, operations, and developer experience

1. **Structured logging and request/run correlation IDs** (only `robots.py` currently logs).
2. **Metrics** for crawl rate, queue depth, outcome statuses, retry counts, robots failures, HTTP error classes, render usage, and DB timing.
3. **Health checks** that verify required crawler tables beyond `urls`, and report store mode clearly (health currently marks memory mode as ok without DB ping).
4. **Pagination/filtering** for `/api/crawler/global/queue` (currently `limit` only) and audit results/history; add `limit` validation (e.g., `Query(ge=1, le=...)`).
5. **Expose more status details** for Site Audit (per-URL errors, queue position) and global crawler (last run summary, robots/asset cache stats via `snapshot()`/`stats()`).
6. **Clean up dependency list**: remove unused `supabase`, `passlib[bcrypt]`, `python-multipart` or implement the features needing them; pin versions for reproducible builds (also pin httpx/httpcore due to pinning coupling).
7. **Docker/dev environment files and seed scripts** for a reproducible local PostgreSQL + app stack (not present in repo).

### 12.5 Testing and QA

1. **Mark the real Playwright test as optional/skipped when Chromium binaries are absent**, or add a CI step that installs browsers; keep the current failure from being mistaken for a code regression.
2. **Add missing tests** for `/stop`, admin secret unset (503), request validation bounds, Postgres payload persistence, robots redirect behavior, asset 304 flow, sitemap discovery failure paths, and Postgres `project_crawl_urls`/`audit_results` integration.
3. **Add backend contract tests** that run the same behavioral suite against `MemoryStore` and `PostgresStore`.
4. **Add coverage reporting, linting, and type checking** (e.g., `pytest-cov`, `ruff`, `mypy`) and wire them into CI; no such config exists now.
5. **Implement placeholder feature tests** (`test_auth`, `test_projects`, `test_database`, `test_crawler`) or delete them in favor of real suites.

---

## 13. Final Summary

### 13.1 What was delivered and verified

- A complete technical reference for the **implemented crawler subsystem** of this repository: shared crawl engine, global crawler, Site Audit crawler, persistence stores, SQL schema, API routes, configuration, security controls, algorithms, and tests.
- **Documentation only:** no code, SQL, environment variables, or configuration files were modified. The only file created is this document at `docs/CRAWLER_TECHNICAL_DOCUMENTATION.md`.
- **Repositories facts confirmed by reading source:**
  - FastAPI backend serves health and crawler info pages, global crawler routes under `/api/crawler/global`, Site Audit routes under `/api/crawler/audit`, a Site Audit health route under `/api/v1/site-audit`, and a gated dev fixture route.
  - `SharedCrawlEngine` implements robots-aware fetching, scope/depth checks, fresh-page reuse, optional Playwright rendering, parsing/discovery, asset caching, content hashing, recrawl scheduling, and history recording.
  - Global crawler has priority scoring, queue retry/resume logic, and shared index persistence; Site Audit has scoped worker-based crawling, ownership-protected endpoints, cancellation, and issue reporting.
  - Persistence is via `PostgresStore` (psycopg 3, synchronous calls in worker threads, manual SQL migrations) or explicit `MemoryStore` when `USE_MEMORY_STORE=true`.
  - 17 tables are defined across `database/shared/crawler.sql`, `database/features/global_crawler.sql`, and `database/features/site_audit.sql`; several columns/tables are not yet wired to code and RLS policies are absent.
  - 19 test files were inspected; verification run collected 82 tests: **77 passed, 1 failed (Playwright browser binary missing), 4 skipped (placeholders)**.

### 13.2 Key risks / gaps in one place

| Area | Gap |
| --- | --- |
| Authorization | Global start/stop uses a static shared secret; read/status endpoints are public; no inbound rate limiting; RLS absent; dev fixture returns JWTs when enabled. |
| Storage parity | Postgres `project_crawl_urls.payload` not persisted; `url_id`/`project_id` columns unpopulated; `audit_results` not unique per URL; unused `asset_cache` / `global_crawler_runs` / `global_crawler_seeds`; unused `robots_cache` store methods. |
| Concurrency/scale | Global crawl loop is sequential despite `GLOBAL_CONCURRENCY`; in-process background tasks and locks do not work across multiple app processes; no queue row claiming/leasing. |
| Robots nuance | Robots checked on original URL only (not redirect targets); meta robots parsed but not enforced; robots fetch not rate-limited by scheduler. |
| Testing | Real browser test fails without installed Chromium; placeholder tests; no coverage/lint/type-check config. |
| Dependencies | Unused packages in `requirements.txt`; httpx/httpcore pinning depends on internal APIs. |

### 13.3 Files inspected

**Backend application/configuration:** `backend/config.py`, `backend/main.py`, `backend/requirements.txt`, `backend/.env.example` (`.env` existence noted, contents not reproduced).  
**Shared crawler:** `backend/shared/crawler/` — `models.py`, `statuses.py`, `runtime.py`, `store.py`, `fetcher.py`, `crawl_manager.py`, `robots.py`, `scheduler.py`, `safety.py`, `pinned_transport.py`, `renderer.py`, `assets.py`, `parser.py`, `url_normalizer.py`, `url_discovery.py`, `data_reuse.py`.  
**Shared support:** `backend/shared/database/connection.py`, `backend/shared/security/authentication.py`, `backend/shared/security/admin.py`, `backend/shared/dev_fixtures.py`, plus the placeholder shared modules under `backend/shared/{database,data_manager,jobs,security,utilities}/`.  
**Feature packages:** `backend/features/global_crawler/{crawler.py,indexer.py,priority.py,routes.py}`; `backend/features/site_audit/{crawler.py,audit_results.py,routes.py,javascript_rendering.py}` plus all placeholder files under `backend/features/` (directory listing and stub pattern verified).  
**Database:** `database/schema.sql`, `database/shared/crawler.sql`, `database/features/global_crawler.sql`, `database/features/site_audit.sql`, `database/migrations/001_crawler_system.sql`, `database/migrations/002_crawler_finalize.sql`, directory listing of remaining SQL placeholders and empty `database/{functions,indexes,policies}/`.  
**Tests and config:** `pytest.ini`, `tests/conftest.py`, and every file under `tests/` listed in Section 2.9; test collection and execution via `.venv\Scripts\python.exe -m pytest`.  
**Docs/root:** `README.md`, existing files in `docs/` (directory listing), root structure; `frontend/` left untouched and out of scope.

**Document location:** `docs/CRAWLER_TECHNICAL_DOCUMENTATION.md`

