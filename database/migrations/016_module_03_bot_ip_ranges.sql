-- Module 03 AH-M03: official crawler IP-range cache and extra verification evidence.
-- Does not delete or rewrite existing ta_bot_requests rows.

ALTER TABLE ta_bot_requests
    ADD COLUMN IF NOT EXISTS provider TEXT,
    ADD COLUMN IF NOT EXISTS verification_method TEXT,
    ADD COLUMN IF NOT EXISTS dns_status TEXT,
    ADD COLUMN IF NOT EXISTS ip_range_status TEXT,
    ADD COLUMN IF NOT EXISTS matched_cidr TEXT,
    ADD COLUMN IF NOT EXISTS ip_range_source TEXT,
    ADD COLUMN IF NOT EXISTS ip_range_refreshed_at TIMESTAMPTZ;

ALTER TABLE ta_bot_requests DROP CONSTRAINT IF EXISTS ta_bot_requests_verification_status_check;
ALTER TABLE ta_bot_requests
    ADD CONSTRAINT ta_bot_requests_verification_status_check
    CHECK (verification_status IN ('verified', 'unverified', 'spoofed'));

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

CREATE INDEX IF NOT EXISTS idx_ta_bot_ip_ranges_refreshed
    ON ta_bot_ip_ranges (source_url, refreshed_at DESC);

ALTER TABLE ta_bot_ip_ranges ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE ta_bot_ip_ranges FROM anon;

DROP POLICY IF EXISTS ta_bot_ip_ranges_read ON ta_bot_ip_ranges;
CREATE POLICY ta_bot_ip_ranges_read ON ta_bot_ip_ranges
    FOR SELECT TO authenticated
    USING (true);
