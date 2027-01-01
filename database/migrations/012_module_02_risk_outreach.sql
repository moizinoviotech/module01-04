-- Module 02 SE-M04: Backlink risk review and outreach.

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
