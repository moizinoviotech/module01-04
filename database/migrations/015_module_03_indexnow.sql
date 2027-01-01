-- Module 03 AH-M08: IndexNow submissions and separate indexing observations.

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
