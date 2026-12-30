# Module 01 — Keyword Research

This package is independent of other application modules.

## Layout

- `keywords_explorer/` — AH-I03 discovery, clustering, intent, internal KD
- `rank_tracker/` — AH-I04 / SE-I04 rank tracking
- `gsc_insights/` — AH-I09 Search Console metrics
- `web_analytics/` — AH-I09 first-party analytics
- `personal_keyword_difficulty/` — SE-M01
- `cannibalization/` — SE-M02
- `map_rank_tracker/` — SE-M07
- `keyword_strategy/` — SE-I03 lists, magic tool, strategy
- `ai_visibility/` — SE-I04 AI mentions, stored separately from Google ranks
- `shared_services/` — Module 01-only metrics, auth, persistence, and crawler adapter
- `routes/` — router aggregation
- `schemas/` — shared request schemas
- `tests/` — module smoke tests

## Dependency rules

- This module may import `shared/` infrastructure.
- `shared/` must not import this module.
- Crawler data is read through `shared_services/crawler_adapter.py`.
- Public API paths remain under `/api/module-01/...` and the existing `/api/v1/*/health` routes.
