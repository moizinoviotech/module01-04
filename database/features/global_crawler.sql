-- Global crawler feature tables.
-- Public crawl data lives in database/shared/crawler.sql.
-- This file stores global crawler run metadata only.

CREATE TABLE IF NOT EXISTS global_crawler_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    status TEXT NOT NULL DEFAULT 'idle',
    seed_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    urls_crawled INTEGER NOT NULL DEFAULT 0,
    urls_failed INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_global_crawler_runs_status
    ON global_crawler_runs(status, started_at DESC);

CREATE TABLE IF NOT EXISTS global_crawler_seeds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    normalized_url TEXT NOT NULL UNIQUE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
