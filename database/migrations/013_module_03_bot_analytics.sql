-- Module 03 AH-M03: Bot analytics request log.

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
