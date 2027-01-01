-- Module 03 AH-M07: SEO patches.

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
