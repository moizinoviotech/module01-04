# Project Overview

SEO analytics workspace with two delivered modules on a shared crawler and Postgres store.

## Delivered

- **Module 01 Keyword Research** — keyword discovery from crawled pages, strategy/magic tool, rank tracking, map grid, GSC import, first-party analytics, cannibalization, personal KD, AI mention tracking
- **Module 02 Backlinks** — domain crawl profile, verified backlinks, unlinked mentions, competitor gap, crawler authority graph, toxic-link flags/outreach, link reports
- **Shared crawler** — global crawler and site-audit crawler (`SEOPlatformBot` / `SEOPlatformSiteAudit`)

## Licensed APIs (optional)

Live volume, CPC, Google SERP, Maps, Ahrefs DR/UR, GSC, GA, and AI answers need the matching API keys in `backend/.env`. Without keys the UI and APIs stay empty instead of fabricating numbers.

## Architecture

- `frontend/` — Vite + React
- `backend/main.py` — FastAPI entry
- `backend/shared/` — crawler, database connection, auth
- `backend/features/` — global crawler + site audit only
- `backend/modules/` — Module 01 and Module 02
- `database/` — SQL schema and migrations
- `docs/` — project documentation
