-- Module 02 AH-M01: Domain Rating and URL Rating observations.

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
