# Database Design

The schema is split into **shared** tables reused across features and **feature-specific** tables.

## Shared tables (`database/shared/`)

| File | Purpose |
| --- | --- |
| `users.sql` | Application users and auth identity |
| `workspaces.sql` | Top-level workspace / billing container |
| `projects.sql` | Projects grouping websites |
| `websites.sql` | Verified websites / domains owned by projects |
| `domains.sql` | Domains, subdomains and authority metrics |
| `urls.sql` | Discovered and normalized URLs |
| `pages.sql` | Crawled page records |
| `links.sql` | Internal and external link graph |
| `crawl_history.sql` | Crawl runs and status |
| `keywords.sql` | Shared keyword dictionary and metrics |
| `data_sources.sql` | Origin of imported or crawled data |
| `data_freshness.sql` | Timestamps and expiry for cached data |

## Feature tables (`database/features/`)

Each feature owns its tables in `database/features/<feature>.sql` (site_audit, site_explorer,
backlinks, keywords_explorer, rank_tracker, content_explorer, traffic_explorer, brand_radar,
web_analytics, bot_analytics, gsc_insights, local_seo, social_media, ai_content, reports, admin).

## Conventions

- Use UUID primary keys and `created_at` / `updated_at` timestamps.
- Reference shared tables via foreign keys instead of duplicating data.
- Add indexes in `database/indexes/`, functions in `database/functions/` and RLS policies in `database/policies/`.
- Apply incremental changes through `database/migrations/`.
