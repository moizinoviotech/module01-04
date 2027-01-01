-- Module 02 AH-I05: Backlink intelligence and content gap.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS bl_link_intelligence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    source_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    source_domain TEXT,
    target_domain TEXT,
    scope TEXT NOT NULL CHECK (scope IN ('internal', 'outgoing', 'inbound')),
    link_type TEXT NOT NULL CHECK (link_type IN ('dofollow', 'nofollow')),
    rel TEXT,
    anchor_text TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'new', 'lost', 'broken', 'dismissed')),
    broken_reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
    target_status INTEGER,
    notes TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bl_link_intelligence_unique UNIQUE (user_id, domain, source_url, target_url)
);

CREATE INDEX IF NOT EXISTS idx_bl_link_intelligence_status
    ON bl_link_intelligence (user_id, domain, status);

CREATE TABLE IF NOT EXISTS bl_content_gaps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    competitor_domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    occurrences INTEGER NOT NULL DEFAULT 1,
    sources JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'dismissed')),
    notes TEXT,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bl_content_gaps_unique UNIQUE (user_id, domain, competitor_domain, keyword)
);

CREATE INDEX IF NOT EXISTS idx_bl_content_gaps_status
    ON bl_content_gaps (user_id, domain, status);

CREATE TABLE IF NOT EXISTS bl_gap_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    new_count INTEGER NOT NULL DEFAULT 0,
    lost_count INTEGER NOT NULL DEFAULT 0,
    broken_count INTEGER NOT NULL DEFAULT 0,
    gap_count INTEGER NOT NULL DEFAULT 0,
    competitors JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bl_gap_runs_domain
    ON bl_gap_runs (user_id, domain, created_at DESC);

ALTER TABLE bl_link_intelligence ENABLE ROW LEVEL SECURITY;
ALTER TABLE bl_content_gaps ENABLE ROW LEVEL SECURITY;
ALTER TABLE bl_gap_runs ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE bl_link_intelligence FROM anon;
REVOKE ALL ON TABLE bl_content_gaps FROM anon;
REVOKE ALL ON TABLE bl_gap_runs FROM anon;

DROP POLICY IF EXISTS bl_link_intelligence_owner ON bl_link_intelligence;
CREATE POLICY bl_link_intelligence_owner ON bl_link_intelligence
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS bl_content_gaps_owner ON bl_content_gaps;
CREATE POLICY bl_content_gaps_owner ON bl_content_gaps
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS bl_gap_runs_owner ON bl_gap_runs;
CREATE POLICY bl_gap_runs_owner ON bl_gap_runs
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());
