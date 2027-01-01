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

`GET /api/module-01/integrations` reports GSC, GA, SERP, Maps, Keyword Planner, DataForSEO, and AI providers as `disconnected` unless credentials exist. SERP and Maps count as connected when SerpAPI or DataForSEO is configured. Live fetch stays disabled until an integration is explicitly approved.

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

Discovery reads existing crawler pages only. It does not start a crawl. Magic Tool modes are `matching` (Matching terms), `questions`, `also_rank` (other keywords on indexed pages that mention the seed), `people_also_talk` (Google People Also Ask via SERP), `long_tail`, and `related`. Keyword overview includes live SERP rows when a ranking source is connected. Volume and CPC stay empty until Keyword Planner is connected. NULL volume or CPC is excluded unless `treat_null_as_zero=true`. Device-specific demand metrics stay unavailable without a measurement source.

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
POST   /api/module-01/strategies/from-list
GET    /api/module-01/strategies
GET    /api/module-01/strategies/{strategy_id}
POST   /api/module-01/strategies/{strategy_id}/clusters
POST   /api/module-01/strategies/clusters/{cluster_id}/items
POST   /api/module-01/strategies/items/move
```

Moving a keyword between clusters or lists does not rewrite search volume, CPC, or difficulty history. Those metrics remain on the shared keyword record. `POST /api/module-01/strategies/from-list` clusters the saved list keywords into strategy topics. Magic Tool reads saved keywords and already indexed crawler pages; it does not start a live crawl.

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

A live check searches Google once per tracked keyword, then stores the project domain and every competitor domain found in those same top-100 results. Ranking lookup prefers SerpAPI, then DataForSEO `serp/google/organic/live/regular`. If no ranking source returns results, checks store `position_status=unavailable` with a dated observation for the project domain and each competitor. Reports keep top-ten coverage and weighted visibility as separate metrics. Current ranking rows include competitor positions from the same check.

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
POST /api/module-01/gsc/properties/{property_id}/refresh
GET  /api/module-01/gsc/properties/{property_id}/reports
```

`POST .../refresh` calls the Search Console Search Analytics API when `GSC_CLIENT_ID`, `GSC_CLIENT_SECRET`, and `GSC_REFRESH_TOKEN` are set. It stores measured query/page/device/country/date rows and never invents clicks. Without credentials it returns `unavailable`.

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

A shared keyword alone is not treated as cannibalization. Cases require overlapping distinctive titles or headings after shared brand suffixes, repeated title templates, and repeated footer headings are ignored. `www` and non-`www` domains are stored as the same report domain. `POST /api/module-01/cannibalization/crawl` keeps the requested path and follows a bounded set of same-domain links. Analyze reports how many indexed pages were used and needs at least 2 pages. Review, notes, and dismiss are supported. Re-analyze dismisses cases that are no longer detected. Pages are never modified automatically. Competing-URL ranks come from stored Rank Tracker rows, then a live Google organic overlay (SerpAPI, then DataForSEO). Missing ranks stay unavailable.

### Map Rank Tracker

```http
POST /api/module-01/map-rank/projects
GET  /api/module-01/map-rank/projects
GET  /api/module-01/map-rank/projects/{id}
POST /api/module-01/map-rank/projects/{id}/check
POST /api/module-01/map-rank/projects/{id}/import
GET  /api/module-01/map-rank/projects/{id}/compare
```

Grid coordinates, selected radius, and tracking dates are stored with each cell. `POST /check` prefers SerpAPI `engine=google_maps` with `q`, `ll=@lat,lng,15.1z`, and `type=search`, then DataForSEO `serp/google/maps/live/advanced`. It matches the tracked domain or business name in `local_results`. Missing rankings stay `unavailable`. They are not filled with invented positions. Live checks need `SERP_API_KEY` or DataForSEO credentials.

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

### Keyword volume / CPC (DataForSEO)

```http
POST /api/module-01/keywords/metrics/refresh-dataforseo
```

Extra path. It does not replace `POST /api/module-01/keywords/metrics/refresh` or any Google Ads endpoint. When `DATAFORSEO_LOGIN` and `DATAFORSEO_PASSWORD` (or `DATAFORSEO_API_KEY`) are set it calls DataForSEO `keywords_data/google_ads/search_volume/live` and stores measured volume/CPC. Without credentials it returns `unavailable` and changes nothing. Optional: `DATAFORSEO_LOCATION_CODE` (default `2840`), `DATAFORSEO_LANGUAGE_CODE` (default `en`).

`GET /api/module-01/magic-tool` uses DataForSEO `keywords_data/google_ads/keywords_for_keywords/live` when credentials are set. Explore persists those keyword ideas with measured volume/CPC. Keyword Difficulty comes from DataForSEO Labs `dataforseo_labs/google/bulk_keyword_difficulty/live` (0-100). Rank Tracker, cannibalization, and Explorer SERP can use DataForSEO Google organic when SerpAPI is not available. Map Rank Tracker can use DataForSEO Google Maps the same way. Values are never invented.

### Database

Module 01 lives in `backend/modules/module_01_keyword_research/`. It uses `database/features/keyword_research.sql`, `database/migrations/005_module_01_rls_and_sources.sql`, `database/migrations/006_module_01_metric_history_rls.sql`, and `database/migrations/007_module_01_gsc_totals.sql`. Private `kr_*` tables have RLS enabled. Anonymous Data API grants are revoked. Authenticated owner policies protect user rows. `kr_metric_history` is readable by authenticated users. Shared crawler tables remain read-only for Module 01 through `shared_services/crawler_adapter.py`.

Feature health endpoints remain available at `/api/v1/keywords-explorer/health`, `/api/v1/rank-tracker/health`, `/api/v1/gsc-insights/health`, `/api/v1/web-analytics/health`, `/api/v1/local-seo/health`, and `/api/v1/backlinks/health`.

## Module 02 — Backlinks

AH-M01 lives in `backend/modules/module_02_backlinks/dr_ur/`. Other Backlinks sub-features will be added as sibling folders.

### AH-M01 Domain Rating (DR) and URL Rating (UR)

```http
GET  /api/module-02/dr-ur?domain=&url=
GET  /api/module-02/dr-ur/compare?left=&right=&left_url=&right_url=
GET  /api/module-02/dr-ur/history?domain=&url=
POST /api/module-02/dr-ur/crawl
POST /api/module-02/dr-ur/observations
GET  /api/module-02/health
```

DR scores a domain's backlink profile. UR scores a page's link strength. They are not Google metrics. Licensed third-party scores include provider, scale, and observation date. Unlicensed scores stay empty. `POST /dr-ur/crawl` runs a bounded same-domain crawl and harvests internal, outbound, and already-indexed inbound links from the crawler store. Lookup returns referring domains, inbound links, internal links, outbound links, strong pages, indexed pages, risk signals, and licensed observation history. Internal crawler strength is labeled separately and is not Ahrefs DR/UR. The crawler cannot discover unknown web-wide backlinks. Compare reports licensed and internal deltas; a licensed DR winner is only named when both sides have licensed scores.

## Module 03 — Technical Audit

AH-M03 lives in `backend/modules/module_03_technical_audit/bot_analytics/`. No paid API is required. Identity checks use reverse DNS, forward confirmation, and cached official IP ranges from Google and OpenAI.

### AH-M03 Bot Analytics and spoofed bots

```http
POST /api/module-03/bot-analytics/ingest
POST /api/module-03/bot-analytics/import
GET  /api/module-03/bot-analytics/report
GET  /api/module-03/health
```

The connected server captures live requests (IP, user agent, URL). Imports accept JSON rows or Combined access-log lines from `server_logs` / `cdn_logs`. A crawler name in the user agent is a claim only. Googlebot is checked against Google's published common-crawler ranges. GPTBot and OAI-SearchBot are checked against OpenAI's published ranges. Bingbot stays on reverse DNS plus forward confirmation. Ranges are cached locally and refreshed daily. Verified, unverified, and spoofed requests are returned in different groups. An IP missing from a published range is not automatically spoofed.
