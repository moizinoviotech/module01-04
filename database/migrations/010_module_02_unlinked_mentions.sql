-- Module 02 AH-M05: Unlinked mentions and link prospects.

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
