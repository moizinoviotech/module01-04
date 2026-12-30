-- Site Audit feature tables.
-- Project ownership and audit reports stay separate from shared public crawl data.
-- Page HTML, hashes, and link relationships are stored once in shared tables.

CREATE TABLE IF NOT EXISTS project_crawls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    start_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    max_urls INTEGER NOT NULL DEFAULT 500,
    max_depth INTEGER,
    concurrency INTEGER NOT NULL DEFAULT 2,
    urls_per_minute NUMERIC NOT NULL DEFAULT 30,
    include_subdomains BOOLEAN NOT NULL DEFAULT FALSE,
    render_js BOOLEAN NOT NULL DEFAULT FALSE,
    urls_crawled INTEGER NOT NULL DEFAULT 0,
    urls_discovered INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_project_crawls_project_id
    ON project_crawls(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_project_crawls_status
    ON project_crawls(status);

CREATE TABLE IF NOT EXISTS project_crawl_urls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_crawl_id UUID NOT NULL REFERENCES project_crawls(id) ON DELETE CASCADE,
    url_id UUID REFERENCES urls(id) ON DELETE SET NULL,
    normalized_url TEXT NOT NULL,
    http_status INTEGER,
    crawl_status TEXT,
    reused BOOLEAN NOT NULL DEFAULT FALSE,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_crawl_id, normalized_url)
);

CREATE INDEX IF NOT EXISTS idx_project_crawl_urls_crawl
    ON project_crawl_urls(project_crawl_id);

CREATE TABLE IF NOT EXISTS audit_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_crawl_id UUID NOT NULL REFERENCES project_crawls(id) ON DELETE CASCADE,
    project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
    normalized_url TEXT NOT NULL,
    http_status INTEGER,
    title TEXT,
    meta_description TEXT,
    canonical_url TEXT,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_results_crawl
    ON audit_results(project_crawl_id, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_results_project
    ON audit_results(project_id);
