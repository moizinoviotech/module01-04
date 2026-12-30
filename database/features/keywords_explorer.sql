-- Module 01 – Keywords Explorer tables.
-- Owns keyword analysis records only. Crawler pages/domains/urls stay in shared crawler tables.
-- Search volume and CPC are stored as NULL until a real measured source exists.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS ke_keywords (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword TEXT NOT NULL,
    normalized_keyword TEXT NOT NULL,
    market TEXT NOT NULL DEFAULT 'default',
    language TEXT NOT NULL DEFAULT 'en',
    source TEXT NOT NULL DEFAULT 'manual',
    search_volume INTEGER,
    cpc NUMERIC,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (normalized_keyword, market, language)
);

CREATE INDEX IF NOT EXISTS idx_ke_keywords_normalized
    ON ke_keywords (normalized_keyword);
CREATE INDEX IF NOT EXISTS idx_ke_keywords_market
    ON ke_keywords (market, language);
CREATE INDEX IF NOT EXISTS idx_ke_keywords_source
    ON ke_keywords (source);

CREATE TABLE IF NOT EXISTS ke_keyword_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id UUID NOT NULL UNIQUE REFERENCES ke_keywords(id) ON DELETE CASCADE,
    difficulty NUMERIC,
    difficulty_method TEXT,
    difficulty_signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    search_volume INTEGER,
    cpc NUMERIC,
    volume_status TEXT NOT NULL DEFAULT 'unavailable',
    cpc_status TEXT NOT NULL DEFAULT 'unavailable',
    calculated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ke_keyword_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    page_id UUID REFERENCES pages(id) ON DELETE SET NULL,
    url_id UUID REFERENCES urls(id) ON DELETE SET NULL,
    domain_id UUID REFERENCES domains(id) ON DELETE SET NULL,
    source_url TEXT,
    source_field TEXT,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    weight NUMERIC NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (keyword_id, page_id, source_field)
);

CREATE INDEX IF NOT EXISTS idx_ke_keyword_sources_keyword
    ON ke_keyword_sources (keyword_id);
CREATE INDEX IF NOT EXISTS idx_ke_keyword_sources_page
    ON ke_keyword_sources (page_id);
CREATE INDEX IF NOT EXISTS idx_ke_keyword_sources_domain
    ON ke_keyword_sources (domain_id);

CREATE TABLE IF NOT EXISTS ke_keyword_suggestions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    seed_keyword TEXT NOT NULL,
    normalized_seed TEXT NOT NULL,
    suggested_keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    relevance_score NUMERIC NOT NULL,
    method TEXT NOT NULL DEFAULT 'internal_ngram_cooccurrence_v1',
    market TEXT NOT NULL DEFAULT 'default',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (normalized_seed, suggested_keyword_id, market)
);

CREATE INDEX IF NOT EXISTS idx_ke_suggestions_seed
    ON ke_keyword_suggestions (normalized_seed, relevance_score DESC);

CREATE TABLE IF NOT EXISTS ke_clusters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_key TEXT NOT NULL,
    label TEXT NOT NULL,
    market TEXT NOT NULL DEFAULT 'default',
    method TEXT NOT NULL DEFAULT 'token_similarity_cooccurrence_v1',
    threshold NUMERIC NOT NULL DEFAULT 0.42,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (cluster_key, market)
);

CREATE INDEX IF NOT EXISTS idx_ke_clusters_market
    ON ke_clusters (market);

CREATE TABLE IF NOT EXISTS ke_cluster_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL REFERENCES ke_clusters(id) ON DELETE CASCADE,
    keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    similarity_score NUMERIC,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (keyword_id),
    UNIQUE (cluster_id, keyword_id)
);

CREATE INDEX IF NOT EXISTS idx_ke_cluster_assignments_cluster
    ON ke_cluster_assignments (cluster_id);

CREATE TABLE IF NOT EXISTS ke_parent_topics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL UNIQUE REFERENCES ke_clusters(id) ON DELETE CASCADE,
    topic TEXT NOT NULL,
    method TEXT NOT NULL DEFAULT 'cluster_frequency_v1',
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ke_search_intents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id UUID NOT NULL UNIQUE REFERENCES ke_keywords(id) ON DELETE CASCADE,
    intent TEXT NOT NULL,
    confidence NUMERIC NOT NULL,
    method TEXT NOT NULL DEFAULT 'rule_based_v1',
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ke_search_intents_intent
    ON ke_search_intents (intent);

CREATE TABLE IF NOT EXISTS ke_analysis_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action TEXT NOT NULL,
    input_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    result_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ke_analysis_history_action
    ON ke_analysis_history (action, created_at DESC);
