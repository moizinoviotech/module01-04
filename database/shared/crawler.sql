-- Shared crawler schema for public web data.
-- Apply manually. Do not run automatically against hosted Supabase.
-- Requires: pgcrypto for gen_random_uuid().

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    root_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_projects_owner_id ON projects(owner_id);

CREATE TABLE IF NOT EXISTS domains (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hostname TEXT NOT NULL UNIQUE,
    url_count INTEGER NOT NULL DEFAULT 0,
    discovered_from TEXT,
    last_crawled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS websites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    origin TEXT NOT NULL UNIQUE,
    hostname TEXT,
    domain_id UUID REFERENCES domains(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_websites_hostname ON websites(hostname);

CREATE TABLE IF NOT EXISTS urls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    normalized_url TEXT NOT NULL UNIQUE,
    hostname TEXT,
    scheme TEXT,
    domain_id UUID REFERENCES domains(id),
    website_id UUID REFERENCES websites(id),
    source_crawler TEXT,
    crawl_status TEXT NOT NULL DEFAULT 'discovered',
    depth INTEGER NOT NULL DEFAULT 0,
    inlink_count INTEGER NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    is_seed BOOLEAN NOT NULL DEFAULT FALSE,
    last_http_status INTEGER,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_crawled_at TIMESTAMPTZ,
    next_crawl_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_urls_hostname ON urls(hostname);
CREATE INDEX IF NOT EXISTS idx_urls_next_crawl_at ON urls(next_crawl_at);
CREATE INDEX IF NOT EXISTS idx_urls_crawl_status ON urls(crawl_status);

CREATE TABLE IF NOT EXISTS pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url_id UUID NOT NULL UNIQUE REFERENCES urls(id) ON DELETE CASCADE,
    http_status INTEGER,
    final_url TEXT,
    canonical_url TEXT,
    title TEXT,
    meta_description TEXT,
    robots_meta TEXT,
    content_hash TEXT,
    headings JSONB NOT NULL DEFAULT '{}'::jsonb,
    images JSONB NOT NULL DEFAULT '[]'::jsonb,
    html TEXT,
    redirect_chain JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_crawler TEXT,
    freshness_seconds INTEGER,
    last_crawled_at TIMESTAMPTZ,
    last_successful_crawl_at TIMESTAMPTZ,
    next_crawl_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pages_content_hash ON pages(content_hash);
CREATE INDEX IF NOT EXISTS idx_pages_last_crawled_at ON pages(last_crawled_at);
CREATE INDEX IF NOT EXISTS idx_pages_http_status ON pages(http_status);

CREATE TABLE IF NOT EXISTS links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    source_url_id UUID REFERENCES urls(id) ON DELETE SET NULL,
    target_url_id UUID REFERENCES urls(id) ON DELETE SET NULL,
    anchor_text TEXT,
    rel TEXT,
    nofollow BOOLEAN NOT NULL DEFAULT FALSE,
    is_internal BOOLEAN NOT NULL DEFAULT FALSE,
    source_crawler TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_url, target_url)
);

CREATE INDEX IF NOT EXISTS idx_links_target_url ON links(target_url);
CREATE INDEX IF NOT EXISTS idx_links_source_url ON links(source_url);

CREATE TABLE IF NOT EXISTS crawl_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    queue_name TEXT NOT NULL,
    normalized_url TEXT NOT NULL,
    priority DOUBLE PRECISION NOT NULL DEFAULT 0,
    depth INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    retry_count INTEGER NOT NULL DEFAULT 0,
    project_crawl_id UUID,
    queue_scope TEXT GENERATED ALWAYS AS (COALESCE(project_crawl_id::text, 'global')) STORED,
    source_crawler TEXT,
    is_seed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_crawl_queue_unique_item
    ON crawl_queue (queue_name, normalized_url, queue_scope);
CREATE INDEX IF NOT EXISTS idx_crawl_queue_status_priority
    ON crawl_queue(queue_name, status, priority DESC);

CREATE TABLE IF NOT EXISTS crawl_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url_id UUID REFERENCES urls(id) ON DELETE SET NULL,
    normalized_url TEXT NOT NULL,
    source_crawler TEXT NOT NULL,
    http_status INTEGER,
    crawl_status TEXT NOT NULL,
    content_hash TEXT,
    error TEXT,
    reused BOOLEAN NOT NULL DEFAULT FALSE,
    crawled_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_crawl_history_url ON crawl_history(normalized_url, crawled_at DESC);
CREATE INDEX IF NOT EXISTS idx_crawl_history_source ON crawl_history(source_crawler, crawled_at DESC);

CREATE TABLE IF NOT EXISTS robots_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    origin TEXT NOT NULL,
    user_agent TEXT NOT NULL,
    body TEXT,
    policy_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status_code INTEGER,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (origin, user_agent)
);

CREATE TABLE IF NOT EXISTS page_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url_id UUID NOT NULL REFERENCES urls(id) ON DELETE CASCADE,
    content_hash TEXT,
    http_status INTEGER,
    title TEXT,
    source_crawler TEXT,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_page_snapshots_url_id ON page_snapshots(url_id, captured_at DESC);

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
CREATE INDEX IF NOT EXISTS idx_crawl_queue_retry ON crawl_queue(status, retry_count);
