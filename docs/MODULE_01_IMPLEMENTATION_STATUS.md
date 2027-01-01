# Module 01 — Keyword Research implementation status

Last updated: 2026-12-31

## Architecture

Module 01 lives in `backend/modules/module_01_keyword_research/`.

| Old location | New location |
|---|---|
| `backend/features/keywords_explorer/` | `backend/modules/module_01_keyword_research/keywords_explorer/` |
| `backend/features/keyword_research/` | `backend/modules/module_01_keyword_research/shared_services/` plus submodule packages |
| `backend/features/rank_tracker/` | `backend/modules/module_01_keyword_research/rank_tracker/` |
| `backend/features/gsc_insights/` | `backend/modules/module_01_keyword_research/gsc_insights/` |
| `backend/features/web_analytics/` | `backend/modules/module_01_keyword_research/web_analytics/` |
| `backend/features/local_seo/` | `backend/modules/module_01_keyword_research/map_rank_tracker/` |

`backend/shared/` still contains crawler, database, security/authentication, utilities, jobs, and data manager infrastructure. Shared code does not import Module 01.

The shared crawler remains at `backend/shared/crawler/`. Module 01 reads crawler data through `shared_services/crawler_adapter.py`. Crawler files, crawler tables, and crawler APIs were not changed during this verification pass.

Public API paths were preserved:

- `/api/module-01/...`
- `/api/v1/keywords-explorer/health`
- `/api/v1/rank-tracker/health`
- `/api/v1/gsc-insights/health`
- `/api/v1/web-analytics/health`
- `/api/v1/local-seo/health`

## Current status

| ID | Feature | Implemented | Tested | Verified | Missing / blocked |
|---|---|---|---|---|---|
| AH-I03 | Keywords Explorer | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Ideas, volume, CPC, and Keyword Difficulty come from DataForSEO when credentials are set. Google Ads Keyword Planner remains an extra volume/CPC path. Clicks and traffic potential stay unavailable without GSC. Device-specific demand metrics are unavailable. DataForSEO Labs KD stays empty if the account has no credit. |
| AH-I04 | Rank Tracker | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Live Google positions use SerpAPI first, then DataForSEO `serp/google/organic/live/regular`. Missing ranks stay unavailable and are not invented. |
| AH-I09 | GSC Insights | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Live GSC OAuth blocked. CTR and hidden-query math work on supplied/imported rows. |
| AH-I09 | Web Analytics | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | First-party events work independently of GA. Live GA import blocked. |
| SE-M01 | Personal Keyword Difficulty | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | General KD overlays DataForSEO Labs KD when available. Ranking strength still depends on a stored Rank Tracker check for that domain and keyword. |
| SE-M02 | Cannibalization Report | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Crawler overlap detection is unchanged. Competing-URL ranks overlay from stored Rank Tracker rows, then live Google organic (SerpAPI, then DataForSEO). Positions stay unavailable if neither source returns a match. |
| SE-M07 | Map Rank Tracker | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Live Maps checks use SerpAPI Google Maps first, then DataForSEO `serp/google/maps/live/advanced`. Missing cells stay `unavailable`. |
| SE-I03 | Keyword Research / Strategy | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Magic Tool uses DataForSEO keyword ideas, volume, CPC, and KD. NULL volume/CPC/KD stay empty unless NULL-as-zero is selected. Google Ads endpoints stay unchanged. |
| SE-I04 | Position Tracking / AI visibility | Yes | Isolated fixtures + live API/UI | Browser, API, and tests | Google positions share the AH-I04 live SERP path (SerpAPI, then DataForSEO). AI mentions stay separate from Google rankings and still need Gemini or SerpAPI AI answers. |

Do not treat isolated fixture results as live Google, GSC, GA, Maps, or AI measurements.

## Fixes applied in this verification pass

- Installed Playwright Chromium 161 / revision 1260 into the configured `PLAYWRIGHT_BROWSERS_PATH`. The renderer regression test now passes. Crawler rendering code was not changed.
- Keywords Explorer now returns stored search volume and CPC when those values exist, and `null` / `unavailable` when they do not.
- Recalculating internal keyword difficulty no longer wipes previously stored volume or CPC.
- SE-I03 Magic Tool and keyword list filters now apply minimum/maximum search volume, minimum/maximum CPC, minimum/maximum keyword difficulty, search intent, and market in the backend.
- Cannibalization now ignores shared brand title suffixes, repeated footer headings, leftover site/brand tokens, and weak character-only title overlap. `www` and non-`www` domains share one report. Rank lookup matches Rank Tracker domains and ranking URLs across www variants. Re-analyze dismisses cases that are no longer detected.
- A NULL volume or CPC is excluded from numeric filters unless `treat_null_as_zero=true`.
- The Keywords Explorer UI now sends those filter controls to the backend.
- Imported GSC property totals are persisted so hidden/anonymized query gaps remain available on later reports. Migration: `database/migrations/007_module_01_gsc_totals.sql`.

## Shared Module 01 services

- Metrics, geo grids, auth, integrations, and persistence live in Module 01 `shared_services/`.
- AH-I03 and SE-I03 share `ke_keywords`.
- AH-I04 and SE-I04 share `kr_rank_*` tables.
- Personal KD and cannibalization calculations live in their own submodule packages.
- Unavailable external metrics stay `null` or `unavailable`. They are not invented.

## Database verification

Live project `fxoiduajfccumssiyfvg` was checked through the backend database connection.

- Crawler tables present: `domains`, `urls`, `pages`, `links`, `crawl_queue`
- Keywords Explorer tables present: 9 `ke_*` tables
- Module 01 tables present: 26 `kr_*` tables
- `kr_*` foreign keys: 35
- `ke_*` foreign keys: 10
- `kr_*` indexes: 43
- `ke_*` indexes: 29
- RLS enabled on all 26 `kr_*` tables
- Every `kr_*` table has an owner or history policy
- `kr_metric_history` has authenticated SELECT
- `kr_gsc_properties` now stores `last_total_clicks` and `last_total_impressions`
- Crawler tables were not altered
- Current crawler counts on 2026-12-30: 211 domains, 1442 URLs, 159 stored pages, 4535 links
- Historical Module 01 rows remain present, including rankings and map results

User isolation is enforced in the backend and covered by API tests. The backend uses the database owner role, so application queries bypass RLS; Data API grants for anonymous users remain revoked.

## Test results

Executed from the repository root with pytest, plus a frontend production build.

| Suite | Result |
|---|---|
| Playwright renderer test | 1 passed |
| Focused Module 01 + architecture + explorer + API + filter/verification + renderer tests | 67 passed |
| Crawler regression subset | 71 passed, 8 skipped |
| Complete backend pytest suite | 136 passed, 10 skipped, 0 failed |
| Frontend unit tests | No frontend test runner is configured |
| Frontend production build | Succeeded |
| Live API checks against `http://127.0.0.1:8000` | Health, empty discovery, applied volume/CPC filters, GSC disconnected, AI unavailable, unauthenticated rank tracker 401 |
| Browser verification of all 9 Module 01 pages | Completed against `http://localhost:5173/` |

### Skipped tests

| Test | Reason |
|---|---|
| `tests/test_auth.py` | Placeholder: auth tests are not implemented yet |
| `tests/test_crawler.py` | Placeholder: crawler tests are not implemented yet |
| `tests/test_database.py` | Placeholder: database tests are not implemented yet |
| `tests/test_projects.py` | Placeholder: projects tests are not implemented yet |
| `tests/test_postgres_integration.py` (6 tests) | These tests still require project ref `qglahvasgmsdxnaxiltc`. The configured application database is `fxoiduajfccumssiyfvg`, so they skip. Module 01 schema was verified separately against the live application project. |

No tests were skipped or removed to hide the Playwright failure. That failure was an environment/browser-install issue and is now resolved in this development environment.

## Live UI observations

- Keywords Explorer listed saved keywords with volume/CPC shown as unavailable.
- Applying min volume 10 and min CPC 0.5 sent those filters to `/api/module-01/keywords` and returned the empty state because live metrics are NULL.
- Invalid domain discovery showed `Invalid domain`.
- `sap.com` discovery returned the honest no-crawler-data message.
- Rank Tracker created a mobile project, stored a pending keyword, and a live check reported unavailable positions.
- 2026-12-31: Rank Tracker, Map Rank Tracker, Cannibalization, and Strategy Builder are wired to DataForSEO according to each service. Integrations report SERP, Maps, and DataForSEO connected. Live DataForSEO Labs/SERP/Maps rows stay empty when the account has no credit.
- GSC Insights showed disconnected status and calculated CTR 2% from 20 clicks / 1000 impressions.
- Web Analytics recorded a first-party page view. Live GA4 fetch is wired and stays disconnected until GA credentials are present.
- Personal KD listed missing signals for a domain with no indexed pages.
- Cannibalization reported that no indexed pages were found and did not start a crawl.
- After the detection fix, live analyze of `rust-lang.org` returned 0 open cases. `python.org` returned 1 open case for platform release pages. Crawl of `https://www.mi.com/us/` indexed 21 pages; analyze returned the overlapping Mi TV Stick and Xiaomi TV Stick 4K pages. Shared `Xiaomi United States` storefront titles are ignored. Review/dismiss still work. Rank positions stay unavailable without a stored Rank Tracker ranking URL.
- Map Rank Tracker opened a 5x5 grid with radius 3 km and unavailable cells.
- Keyword Strategy Builder loaded saved lists and strategies.
- AI Search Visibility runs live checks from Gemini when search grounding is available, otherwise from Google AI Mode / AI Overview citations via SerpAPI. Mentions stay separate from Google rankings.

## Blocked external integrations

- Google Search Console OAuth
- Google Analytics import (live GA4 fetch is wired; credentials are not in `.env` yet)
- DataForSEO Labs Keyword Difficulty / some live SERP and Maps tasks if the DataForSEO account has no credit (HTTP 402). Rank Tracker and Maps prefer SerpAPI when `SERP_API_KEY` is set.
- AI search monitoring stays on Gemini / SerpAPI AI answers; it does not use DataForSEO

These adapters report `disconnected` or `unavailable` and never invent data.

Playwright Chromium is installed in this development environment. Other machines still need:

```bash
python -m playwright install chromium
```

## Final confirmation

1. `shared/` contains common infrastructure only.
2. `modules/` contains the independent Module 01 package.
3. Module 01 remains independently organized. Folders were not restructured in this pass.
4. The shared crawler remains independent and functional.
5. Module 01 APIs and frontend work against the current package.
6. Postgres integration works for the application project `fxoiduajfccumssiyfvg`.
7. Available tests were executed. Live Google ranks/Maps can come from SerpAPI or DataForSEO. GSC/GA remain blocked without OAuth. DataForSEO Labs/SERP/Maps stay empty without account credit.
8. Module 02 was not started.
