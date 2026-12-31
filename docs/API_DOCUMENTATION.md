# API Documentation

Base URL: `http://localhost:8000`

Health check:

```http
GET /health
GET /health/db
```

`GET /health` includes database store status and the configured Supabase project ref. It never returns credentials.

Global crawler start/stop require the `X-Crawler-Admin-Secret` header.

## Module 01 — Keyword Research

Interactive docs: `http://localhost:8000/docs`

AH-I03 and SE-I03 share `ke_keywords` and Keywords Explorer discovery. AH-I04 and SE-I04 share rank-tracker tables. Search volume, CPC, clicks, rankings, Maps positions, GSC rows, GA rows, and AI mentions stay `null` or `unavailable` until an authorized source is connected. Internal scores such as KD, personal KD, top-ten coverage, and weighted visibility are labeled as estimates.

### Session and integrations

```http
POST /api/module-01/session
GET  /api/module-01/integrations
```

Private Module 01 routes require `Authorization: Bearer <token>`.

`GET /api/module-01/integrations` reports GSC, GA, SERP, Maps, and AI providers as `disconnected` unless credentials exist. Live fetch stays disabled until an integration is explicitly approved.

### AH-I03 / SE-I03 Keywords Explorer and Magic Tool

```http
POST   /api/module-01/keywords/discover/domain
POST   /api/module-01/keywords/discover/seed
POST   /api/module-01/keywords
GET    /api/module-01/keywords
GET    /api/module-01/keywords/{keyword_id}
GET    /api/module-01/keywords/{keyword_id}/overview
GET    /api/module-01/keywords/{keyword_id}/related
GET    /api/module-01/keywords/{keyword_id}/difficulty
GET    /api/module-01/keywords/clusters
GET    /api/module-01/keywords/topics
POST   /api/module-01/keywords/clustering/run
GET    /api/module-01/magic-tool
```

Discovery reads existing crawler pages only. It does not start a crawl. Magic Tool and keyword list filters apply stored search volume, CPC, keyword difficulty, intent, and market values. NULL volume or CPC is excluded unless `treat_null_as_zero=true`. Device-specific demand metrics stay unavailable without a measurement source.

### Saved lists and strategy builder

```http
POST   /api/module-01/lists
GET    /api/module-01/lists
PATCH  /api/module-01/lists/{list_id}
GET    /api/module-01/lists/{list_id}
POST   /api/module-01/lists/{list_id}/items
DELETE /api/module-01/lists/{list_id}/items/{keyword_id}
POST   /api/module-01/lists/{list_id}/items/move
GET    /api/module-01/lists/{list_id}/export
POST   /api/module-01/strategies
GET    /api/module-01/strategies
GET    /api/module-01/strategies/{strategy_id}
POST   /api/module-01/strategies/{strategy_id}/clusters
POST   /api/module-01/strategies/clusters/{cluster_id}/items
POST   /api/module-01/strategies/items/move
```

Moving a keyword between clusters or lists does not rewrite search volume, CPC, or difficulty history. Those metrics remain on the shared keyword record.

### AH-I04 / SE-I04 Rank Tracker and Position Tracking

```http
POST /api/module-01/rank-tracker/projects
GET  /api/module-01/rank-tracker/projects
GET  /api/module-01/rank-tracker/projects/{id}/keywords
POST /api/module-01/rank-tracker/projects/{id}/keywords
POST /api/module-01/rank-tracker/projects/{id}/keywords/bulk
DELETE /api/module-01/rank-tracker/projects/{id}/keywords/{keyword_id}
POST /api/module-01/rank-tracker/projects/{id}/competitors
DELETE /api/module-01/rank-tracker/projects/{id}/competitors/{competitor_id}
POST /api/module-01/rank-tracker/projects/{id}/check
POST /api/module-01/rank-tracker/projects/{id}/rankings/import
GET  /api/module-01/rank-tracker/projects/{id}/reports
POST /api/module-01/rank-tracker/projects/{id}/alerts
GET  /api/module-01/rank-tracker/projects/{id}/alerts
```

A live check searches Google once per tracked keyword, then stores the project domain and every competitor domain found in those same top-100 results. If no ranking source is connected, checks store `position_status=unavailable` with a dated observation for the project domain and each competitor. Reports keep top-ten coverage and weighted visibility as separate metrics. Current ranking rows include competitor positions from the same check.

Top-ten coverage = (keywords ranking in positions 1–10 / tracked keywords) × 100.

Weighted visibility = (sum of position weights / tracked keywords) × 100, using the documented `POSITION_WEIGHTS` curve.

Share of voice uses each compared domain's weighted visibility.

Alert events fire only when a keyword crosses a threshold. Remaining on the same side of the threshold does not create another notification.

Ranking import requires an explicit non-fabricated source. Values such as `google`, `invented`, `fake`, `demo`, and `sample` are rejected.

### GSC Insights

```http
GET  /api/module-01/gsc/status
POST /api/module-01/gsc/properties
POST /api/module-01/gsc/ctr
POST /api/module-01/gsc/analyze
POST /api/module-01/gsc/properties/{property_id}/import
GET  /api/module-01/gsc/properties/{property_id}/reports
```

CTR = (Clicks / Impressions) × 100.

Hidden or anonymized queries are not treated as zero. Visible query rows may not add up to property totals.

Report query params: `start`, `end`, `compare_start`, `compare_end`, `brand`.

### Web Analytics and GA import

```http
POST /api/module-01/analytics/sites
GET  /api/module-01/analytics/sites
POST /api/module-01/analytics/sites/{id}/collect
GET  /api/module-01/analytics/sites/{id}/dashboard
POST /api/module-01/analytics/sites/{id}/funnels
POST /api/module-01/analytics/sites/{id}/ga-import
POST /api/module-01/analytics/sites/{id}/ga-refresh
```

First-party events, Search Console rows, and Google Analytics imports stay in separate stores. Dashboard reads require the site owner. Event collection accepts first-party beacons for an existing site id. `POST .../ga-refresh` calls the GA4 Data API when OAuth or a service account is configured, stores measured users/sessions/page views, and never invents analytics numbers. A single API key cannot read private GA4 property reports.

### Personal Keyword Difficulty

```http
POST /api/module-01/personal-kd
GET /api/module-01/personal-kd/history?domain=<optional>
```

Returns general KD and personal KD separately, plus topical, content, title/heading, internal-link, backlink, and ranking factors. Missing signals stay marked unavailable. The history endpoint lists the caller's saved calculations sorted by personal KD (realistic terms first) with the `personal_delta` between the general estimate and the personal score.

### Cannibalization

```http
POST  /api/module-01/cannibalization/run
GET   /api/module-01/cannibalization
PATCH /api/module-01/cannibalization/{case_id}
```

A shared keyword alone is not treated as cannibalization. Cases require overlapping distinctive titles or headings after shared brand suffixes, repeated title templates, and repeated footer headings are ignored. `www` and non-`www` domains are stored as the same report domain. `POST /api/module-01/cannibalization/crawl` keeps the requested path and follows a bounded set of same-domain links. Analyze reports how many indexed pages were used and needs at least 2 pages. Review, notes, and dismiss are supported. Re-analyze dismisses cases that are no longer detected. Pages are never modified automatically. Competing-URL ranks stay unavailable unless Rank Tracker already stored a matching ranking URL.

### Map Rank Tracker

```http
POST /api/module-01/map-rank/projects
GET  /api/module-01/map-rank/projects
GET  /api/module-01/map-rank/projects/{id}
POST /api/module-01/map-rank/projects/{id}/check
POST /api/module-01/map-rank/projects/{id}/import
GET  /api/module-01/map-rank/projects/{id}/compare
```

Grid coordinates, selected radius, and tracking dates are stored with each cell. `POST /check` calls SerpAPI `engine=google_maps` with `q`, `ll=@lat,lng,15.1z`, and `type=search`, then matches the tracked domain or business name in `local_results`. Missing rankings stay `unavailable`. They are not filled with invented positions. `SERP_API_KEY` is required for live checks.

### AI Search Visibility

```http
GET  /api/module-01/ai-visibility
POST /api/module-01/ai-visibility/import
POST /api/module-01/ai-visibility/check
```

AI mentions are stored separately from Google ranking positions and are never combined into the same ranking metric.

The check endpoint runs a live lookup when Gemini and/or SerpAPI is configured. It first asks Gemini with Google Search grounding, measures brand/domain mentions from the returned answer and cited URLs, and stores the result. If Gemini search grounding is unavailable, it fetches a live Google AI Mode or AI Overview answer through SerpAPI and measures citations from those references. Without either source it returns `unavailable` and stores nothing.

### Keyword volume / CPC (Google Ads)

```http
POST /api/module-01/keywords/metrics/refresh
```

Fetches measured search volume and CPC from the Google Ads Keyword Planner `generateKeywordIdeas` API for saved keywords that do not have volume yet (or for an explicit `keyword_ids` list). Requires `GOOGLE_ADS_DEVELOPER_TOKEN`, `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, and `GOOGLE_ADS_CUSTOMER_ID`. A single Google API key is not enough. Without credentials it returns `unavailable` and changes nothing. Optional: `GOOGLE_ADS_GEO_TARGET` (default `geoTargetConstants/2840`), `GOOGLE_ADS_LANGUAGE` (default `languageConstants/1000`), `GOOGLE_ADS_API_VERSION` (default `v26`). Keywords Explorer also fills missing volume/CPC on list and discovery when Keyword Planner is connected.

### Database

Module 01 lives in `backend/modules/module_01_keyword_research/`. It uses `database/features/keyword_research.sql`, `database/migrations/005_module_01_rls_and_sources.sql`, `database/migrations/006_module_01_metric_history_rls.sql`, and `database/migrations/007_module_01_gsc_totals.sql`. Private `kr_*` tables have RLS enabled. Anonymous Data API grants are revoked. Authenticated owner policies protect user rows. `kr_metric_history` is readable by authenticated users. Shared crawler tables remain read-only for Module 01 through `shared_services/crawler_adapter.py`.

Feature health endpoints remain available at `/api/v1/keywords-explorer/health`, `/api/v1/rank-tracker/health`, `/api/v1/gsc-insights/health`, `/api/v1/web-analytics/health`, and `/api/v1/local-seo/health`.
