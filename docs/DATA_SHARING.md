# Data Sharing

To avoid redundant crawling and API usage, features share collected data.

## Principles

1. **Single source of truth** – shared tables (`urls`, `pages`, `links`, `keywords`, `domains`) store raw collected data.
2. **Feature views** – feature modules read from shared tables and store only derived results.
3. **Freshness tracking** – `data_freshness` records when each domain/URL/keyword dataset was last refreshed; `shared/data_manager/freshness.py` decides whether cached data can be reused.
4. **Deduplication** – `shared/data_manager/duplicate_checker.py` prevents duplicate URLs, pages or keyword rows before insert.
5. **Incremental updates** – `shared/data_manager/incremental_update.py` refreshes only stale records.
6. **Reuse first** – `shared/data_manager/data_reuse.py` checks existing data before triggering a new crawl or external API call.

## Data flow

```text
crawler / imports  ->  shared tables  ->  feature queries  ->  API routes  ->  frontend
```
