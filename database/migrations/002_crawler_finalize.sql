-- Additive crawler finalization migration.
-- Safe to apply after 001_crawler_system.sql.

ALTER TABLE crawl_queue
    ADD COLUMN IF NOT EXISTS retry_count INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_crawl_queue_retry ON crawl_queue(status, retry_count);

CREATE TABLE IF NOT EXISTS asset_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    normalized_url TEXT NOT NULL UNIQUE,
    content_type TEXT,
    etag TEXT,
    last_modified TEXT,
    cache_control TEXT,
    size_bytes INTEGER,
    status_code INTEGER,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_asset_cache_expires_at ON asset_cache(expires_at);

ALTER TABLE project_crawls
    ADD COLUMN IF NOT EXISTS max_depth INTEGER,
    ADD COLUMN IF NOT EXISTS include_subdomains BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS render_js BOOLEAN NOT NULL DEFAULT FALSE;
