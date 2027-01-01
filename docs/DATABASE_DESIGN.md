# Database Design

Apply `database/shared/crawler.sql` first, then the feature SQL files, then numbered files in `database/migrations/`.

## Shared (`database/shared/crawler.sql`)

Users, projects, domains, URLs, pages, links, crawl queue, and related crawler tables live in one file. Placeholder TODO SQL files were removed.

## Feature SQL (`database/features/`)

| File | Purpose |
| --- | --- |
| `global_crawler.sql` | Global crawler run metadata |
| `site_audit.sql` | Project audit crawls |
| `keywords_explorer.sql` | `ke_*` keyword tables |
| `keyword_research.sql` | Module 01 `kr_*` tables |
| `rank_tracker.sql` | Rank tracker tables |
| `gsc_insights.sql` | GSC property/query storage |
| `web_analytics.sql` | First-party analytics |
| `local_seo.sql` | Map rank tracker |
| `backlinks.sql` | Module 02 rating, mention, gap, risk tables |

## Migrations (`database/migrations/`)

Incremental patches `001`–`016` (crawler, Module 01 RLS/indexes, Module 02 DR/UR, unlinked mentions, gap, risk/outreach, Module 03 bot request log, SEO patches, IndexNow, official crawler IP-range cache).

## Conventions

- UUID primary keys and `created_at` / `updated_at`
- Licensed third-party scores stay NULL unless a licensed provider writes them
- Do not invent Google volume, CPC, rank, DR, or UR in application code
