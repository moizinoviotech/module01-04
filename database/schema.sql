-- Master schema load order. Apply files manually (no automatic runner).
--
-- Order:
--   1. database/shared/crawler.sql
--   2. database/features/global_crawler.sql
--   3. database/features/site_audit.sql
--   4. database/features/keywords_explorer.sql
--   5. database/features/keyword_research.sql
--   6. database/features/rank_tracker.sql
--   7. database/features/gsc_insights.sql
--   8. database/features/web_analytics.sql
--   9. database/features/local_seo.sql
--  10. database/features/backlinks.sql
--  11. database/migrations/001_crawler_system.sql through 016_module_03_bot_ip_ranges.sql

-- Bot analytics request log (AH-M03).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS ta_bot_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ip TEXT NOT NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    claimed_bot TEXT,
    verified_bot TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('verified', 'unverified', 'spoofed')),
    verification_reason TEXT,
    ptr_hostname TEXT,
    provider TEXT,
    verification_method TEXT,
    dns_status TEXT,
    ip_range_status TEXT,
    matched_cidr TEXT,
    ip_range_source TEXT,
    ip_range_refreshed_at TIMESTAMPTZ,
    url TEXT,
    method TEXT,
    status_code INTEGER,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source TEXT NOT NULL DEFAULT 'ingest',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ta_bot_requests_status
    ON ta_bot_requests (user_id, verification_status, verified_bot);

CREATE INDEX IF NOT EXISTS idx_ta_bot_requests_requested_at
    ON ta_bot_requests (user_id, requested_at DESC);

ALTER TABLE ta_bot_requests ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE ta_bot_requests FROM anon;

DROP POLICY IF EXISTS ta_bot_requests_owner ON ta_bot_requests;
CREATE POLICY ta_bot_requests_owner ON ta_bot_requests
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

CREATE TABLE IF NOT EXISTS ta_bot_ip_ranges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider TEXT NOT NULL,
    crawler_name TEXT NOT NULL,
    cidr TEXT NOT NULL,
    source_url TEXT NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ta_bot_ip_ranges_unique UNIQUE (source_url, crawler_name, cidr)
);

CREATE INDEX IF NOT EXISTS idx_ta_bot_ip_ranges_crawler
    ON ta_bot_ip_ranges (crawler_name, provider);

ALTER TABLE ta_bot_ip_ranges ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE ta_bot_ip_ranges FROM anon;

DROP POLICY IF EXISTS ta_bot_ip_ranges_read ON ta_bot_ip_ranges;
CREATE POLICY ta_bot_ip_ranges_read ON ta_bot_ip_ranges
    FOR SELECT TO authenticated
    USING (true);

-- SEO patches (AH-M07).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS ta_seo_patches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    page_url TEXT NOT NULL,
    page_title TEXT,
    field TEXT NOT NULL CHECK (field IN ('title', 'meta_description')),
    current_value TEXT NOT NULL DEFAULT '',
    proposed_value TEXT NOT NULL DEFAULT '',
    previous_value TEXT,
    status TEXT NOT NULL DEFAULT 'suggested' CHECK (status IN ('suggested', 'approved', 'applied', 'rejected', 'rolled_back')),
    reason TEXT NOT NULL DEFAULT 'manual',
    notes TEXT,
    suggested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ,
    applied_at TIMESTAMPTZ,
    rolled_back_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ta_seo_patches_unique UNIQUE (user_id, page_url, field)
);

CREATE INDEX IF NOT EXISTS idx_ta_seo_patches_status
    ON ta_seo_patches (user_id, status);

ALTER TABLE ta_seo_patches ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE ta_seo_patches FROM anon;

DROP POLICY IF EXISTS ta_seo_patches_owner ON ta_seo_patches;
CREATE POLICY ta_seo_patches_owner ON ta_seo_patches
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

-- IndexNow submissions and separate indexing observations (AH-M08).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS ta_indexnow_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    host TEXT NOT NULL,
    action_type TEXT NOT NULL CHECK (action_type IN ('added', 'updated', 'deleted')),
    urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    engine TEXT,
    endpoint TEXT,
    http_status INTEGER,
    accepted BOOLEAN NOT NULL DEFAULT FALSE,
    response_body TEXT,
    key_check JSONB NOT NULL DEFAULT '{}'::jsonb,
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ta_indexnow_submissions_time
    ON ta_indexnow_submissions (user_id, submitted_at DESC);

CREATE TABLE IF NOT EXISTS ta_indexnow_observations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    submission_id UUID REFERENCES ta_indexnow_submissions(id) ON DELETE SET NULL,
    url TEXT NOT NULL,
    indexing_status TEXT NOT NULL DEFAULT 'pending' CHECK (indexing_status IN ('pending', 'indexed', 'not_indexed', 'unknown')),
    source TEXT NOT NULL DEFAULT 'manual_check',
    note TEXT,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ta_indexnow_observations_url
    ON ta_indexnow_observations (user_id, url);

ALTER TABLE ta_indexnow_submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE ta_indexnow_observations ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE ta_indexnow_submissions FROM anon;
REVOKE ALL ON TABLE ta_indexnow_observations FROM anon;

DROP POLICY IF EXISTS ta_indexnow_submissions_owner ON ta_indexnow_submissions;
CREATE POLICY ta_indexnow_submissions_owner ON ta_indexnow_submissions
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS ta_indexnow_observations_owner ON ta_indexnow_observations;
CREATE POLICY ta_indexnow_observations_owner ON ta_indexnow_observations
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());
