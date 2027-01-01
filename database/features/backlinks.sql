-- Module 02 Backlinks: Domain Rating and URL Rating observations.
-- Licensed third-party DR/UR stay NULL unless a licensed provider writes a row.
-- These scores are not Google metrics.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS bl_rating_observations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    target_type TEXT NOT NULL CHECK (target_type IN ('domain', 'url')),
    target TEXT NOT NULL,
    metric TEXT NOT NULL CHECK (metric IN ('dr', 'ur')),
    score NUMERIC,
    status TEXT NOT NULL DEFAULT 'unavailable',
    provider TEXT,
    scale TEXT NOT NULL DEFAULT '0-100',
    licensed BOOLEAN NOT NULL DEFAULT FALSE,
    source TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bl_rating_licensed_score CHECK (
        (licensed = TRUE AND score IS NOT NULL)
        OR (licensed = FALSE AND score IS NULL)
    ),
    CONSTRAINT bl_rating_score_range CHECK (
        score IS NULL OR (score >= 0 AND score <= 100)
    )
);

CREATE INDEX IF NOT EXISTS idx_bl_rating_target_observed
    ON bl_rating_observations (target_type, target, metric, observed_at DESC);

ALTER TABLE bl_rating_observations ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE bl_rating_observations FROM anon;

GRANT SELECT ON TABLE bl_rating_observations TO authenticated;

DROP POLICY IF EXISTS bl_rating_observations_read ON bl_rating_observations;
CREATE POLICY bl_rating_observations_read ON bl_rating_observations
    FOR SELECT TO authenticated
    USING (true);

-- Unlinked mentions and link prospects (AH-M05).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS bl_unlinked_mentions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    brand TEXT NOT NULL,
    tracked_domain TEXT NOT NULL,
    page_url TEXT NOT NULL,
    page_domain TEXT,
    page_title TEXT,
    mention_in JSONB NOT NULL DEFAULT '[]'::jsonb,
    snippet TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'linked', 'dismissed')),
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'crawler',
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bl_unlinked_mentions_unique UNIQUE (user_id, tracked_domain, page_url)
);

CREATE INDEX IF NOT EXISTS idx_bl_unlinked_mentions_status
    ON bl_unlinked_mentions (user_id, tracked_domain, status);

CREATE TABLE IF NOT EXISTS bl_link_prospects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    competitor_domain TEXT NOT NULL,
    source_domain TEXT NOT NULL,
    source_url TEXT,
    source_title TEXT,
    competitor_url TEXT,
    anchor_text TEXT,
    rel TEXT,
    nofollow BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'contacted', 'linked', 'dismissed')),
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'crawler',
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bl_link_prospects_unique UNIQUE (user_id, competitor_domain, source_domain)
);

CREATE INDEX IF NOT EXISTS idx_bl_link_prospects_status
    ON bl_link_prospects (user_id, competitor_domain, status);

ALTER TABLE bl_unlinked_mentions ENABLE ROW LEVEL SECURITY;
ALTER TABLE bl_link_prospects ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE bl_unlinked_mentions FROM anon;
REVOKE ALL ON TABLE bl_link_prospects FROM anon;

DROP POLICY IF EXISTS bl_unlinked_mentions_owner ON bl_unlinked_mentions;
CREATE POLICY bl_unlinked_mentions_owner ON bl_unlinked_mentions
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS bl_link_prospects_owner ON bl_link_prospects;
CREATE POLICY bl_link_prospects_owner ON bl_link_prospects
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

-- Backlink intelligence and content gap (AH-I05).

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

-- Backlink risk review and outreach (SE-M04).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS bl_risk_flags (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    source_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    flag_type TEXT NOT NULL,
    signal_detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'dismissed')),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ,
    CONSTRAINT bl_risk_flags_unique UNIQUE (user_id, domain, source_url, target_url, flag_type)
);

CREATE INDEX IF NOT EXISTS idx_bl_risk_flags_status
    ON bl_risk_flags (user_id, domain, status);

CREATE TABLE IF NOT EXISTS bl_review_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    flag_id UUID REFERENCES bl_risk_flags(id) ON DELETE SET NULL,
    action_type TEXT NOT NULL CHECK (action_type IN ('removal_review', 'outreach_opportunity')),
    source_url TEXT,
    target_url TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_bl_review_actions_status
    ON bl_review_actions (user_id, domain, status);

-- Outreach pipeline stages for the existing prospects tables.
ALTER TABLE bl_unlinked_mentions DROP CONSTRAINT IF EXISTS bl_unlinked_mentions_status_check;
ALTER TABLE bl_unlinked_mentions ADD CONSTRAINT bl_unlinked_mentions_status_check
    CHECK (status IN ('open', 'contacted', 'replied', 'linked', 'dismissed'));

ALTER TABLE bl_link_prospects DROP CONSTRAINT IF EXISTS bl_link_prospects_status_check;
ALTER TABLE bl_link_prospects ADD CONSTRAINT bl_link_prospects_status_check
    CHECK (status IN ('open', 'contacted', 'replied', 'placed', 'linked', 'dismissed'));

ALTER TABLE bl_risk_flags ENABLE ROW LEVEL SECURITY;
ALTER TABLE bl_review_actions ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE bl_risk_flags FROM anon;
REVOKE ALL ON TABLE bl_review_actions FROM anon;

DROP POLICY IF EXISTS bl_risk_flags_owner ON bl_risk_flags;
CREATE POLICY bl_risk_flags_owner ON bl_risk_flags
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS bl_review_actions_owner ON bl_review_actions;
CREATE POLICY bl_review_actions_owner ON bl_review_actions
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());
