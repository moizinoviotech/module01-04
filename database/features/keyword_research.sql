-- Module 01 Keyword Research tables.
-- Reuses ke_keywords / ke_keyword_metrics from Keywords Explorer.
-- Does not modify crawler-owned tables.
-- Search volume, CPC, rankings, GSC, GA, Maps, and AI mentions stay NULL
-- until an authorized source writes a real observation.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS kr_rank_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'US',
    city TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    search_engine TEXT NOT NULL DEFAULT 'google',
    device TEXT NOT NULL DEFAULT 'desktop',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_rank_projects_user ON kr_rank_projects (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS kr_tracked_keywords (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    keyword_id UUID REFERENCES ke_keywords(id) ON DELETE SET NULL,
    keyword TEXT NOT NULL,
    normalized_keyword TEXT NOT NULL,
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    group_name TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, normalized_keyword)
);

CREATE INDEX IF NOT EXISTS idx_kr_tracked_keywords_project ON kr_tracked_keywords (project_id);

CREATE TABLE IF NOT EXISTS kr_competitors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    domain TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, domain)
);

CREATE TABLE IF NOT EXISTS kr_rankings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    tracked_keyword_id UUID NOT NULL REFERENCES kr_tracked_keywords(id) ON DELETE CASCADE,
    domain TEXT NOT NULL,
    ranking_url TEXT,
    position INTEGER,
    position_status TEXT NOT NULL DEFAULT 'unavailable',
    serp_features JSONB NOT NULL DEFAULT '[]'::jsonb,
    featured_snippet BOOLEAN,
    local_pack BOOLEAN,
    country TEXT,
    city TEXT,
    language TEXT,
    device TEXT,
    search_engine TEXT,
    source TEXT NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_rankings_project_checked
    ON kr_rankings (project_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_kr_rankings_keyword
    ON kr_rankings (tracked_keyword_id, checked_at DESC);

CREATE TABLE IF NOT EXISTS kr_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    tracked_keyword_id UUID REFERENCES kr_tracked_keywords(id) ON DELETE CASCADE,
    threshold INTEGER NOT NULL,
    last_side TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_alert_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alert_id UUID NOT NULL REFERENCES kr_alerts(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    tracked_keyword_id UUID,
    previous_position INTEGER,
    current_position INTEGER,
    threshold INTEGER NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_keyword_lists (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_keyword_list_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    list_id UUID NOT NULL REFERENCES kr_keyword_lists(id) ON DELETE CASCADE,
    keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (list_id, keyword_id)
);

CREATE TABLE IF NOT EXISTS kr_strategies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_strategy_clusters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    strategy_id UUID NOT NULL REFERENCES kr_strategies(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    pillar_keyword_id UUID REFERENCES ke_keywords(id) ON DELETE SET NULL,
    suggested_pillar_page TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_strategy_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL REFERENCES kr_strategy_clusters(id) ON DELETE CASCADE,
    keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'supporting',
    suggested_page TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (cluster_id, keyword_id)
);

CREATE TABLE IF NOT EXISTS kr_metric_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id UUID NOT NULL REFERENCES ke_keywords(id) ON DELETE CASCADE,
    metric_name TEXT NOT NULL,
    metric_value NUMERIC,
    metric_status TEXT NOT NULL DEFAULT 'unavailable',
    market TEXT NOT NULL DEFAULT 'default',
    device TEXT,
    source TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_metric_history_keyword
    ON kr_metric_history (keyword_id, metric_name, observed_at DESC);

CREATE TABLE IF NOT EXISTS kr_personal_kd (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    normalized_keyword TEXT NOT NULL,
    general_kd NUMERIC,
    personal_kd NUMERIC,
    factors JSONB NOT NULL DEFAULT '{}'::jsonb,
    missing_signals JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommendation TEXT,
    method TEXT NOT NULL,
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_cannibal_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    domain TEXT NOT NULL,
    keyword TEXT NOT NULL,
    normalized_keyword TEXT NOT NULL,
    similarity NUMERIC,
    severity TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    review_status TEXT NOT NULL DEFAULT 'open',
    notes TEXT,
    first_detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, domain, normalized_keyword)
);

CREATE TABLE IF NOT EXISTS kr_cannibal_urls (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES kr_cannibal_cases(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    title TEXT,
    ranking_position INTEGER,
    ranking_status TEXT NOT NULL DEFAULT 'unavailable',
    first_detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (case_id, url)
);

CREATE TABLE IF NOT EXISTS kr_cannibal_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES kr_cannibal_cases(id) ON DELETE CASCADE,
    snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_map_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    business_name TEXT,
    domain TEXT,
    keyword TEXT NOT NULL,
    location_label TEXT,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    radius_km NUMERIC NOT NULL,
    grid_size INTEGER NOT NULL,
    keywords JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_map_grid_points (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_map_projects(id) ON DELETE CASCADE,
    row_index INTEGER NOT NULL,
    col_index INTEGER NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    UNIQUE (project_id, row_index, col_index)
);

CREATE TABLE IF NOT EXISTS kr_map_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES kr_map_projects(id) ON DELETE CASCADE,
    grid_point_id UUID NOT NULL REFERENCES kr_map_grid_points(id) ON DELETE CASCADE,
    keyword TEXT NOT NULL,
    position INTEGER,
    position_status TEXT NOT NULL DEFAULT 'unavailable',
    source TEXT NOT NULL,
    tracked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_map_results_project
    ON kr_map_results (project_id, tracked_at DESC);

CREATE TABLE IF NOT EXISTS kr_gsc_properties (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    property_url TEXT NOT NULL,
    connection_status TEXT NOT NULL DEFAULT 'disconnected',
    last_total_clicks INTEGER,
    last_total_impressions INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, property_url)
);

CREATE TABLE IF NOT EXISTS kr_gsc_performance (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id UUID NOT NULL REFERENCES kr_gsc_properties(id) ON DELETE CASCADE,
    observed_date DATE NOT NULL,
    query TEXT,
    page TEXT,
    country TEXT,
    device TEXT,
    search_appearance TEXT,
    clicks INTEGER,
    impressions INTEGER,
    ctr NUMERIC,
    position NUMERIC,
    query_visibility TEXT NOT NULL DEFAULT 'visible',
    source TEXT NOT NULL DEFAULT 'google_search_console',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_gsc_performance_property_date
    ON kr_gsc_performance (property_id, observed_date DESC);

CREATE TABLE IF NOT EXISTS kr_analytics_sites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_analytics_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL REFERENCES kr_analytics_sites(id) ON DELETE CASCADE,
    event_name TEXT NOT NULL,
    visitor_id TEXT,
    session_id TEXT,
    page_url TEXT,
    referrer TEXT,
    source TEXT,
    device TEXT,
    browser TEXT,
    country TEXT,
    is_exit BOOLEAN NOT NULL DEFAULT FALSE,
    is_conversion BOOLEAN NOT NULL DEFAULT FALSE,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_analytics_events_site_time
    ON kr_analytics_events (site_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS kr_analytics_funnels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL REFERENCES kr_analytics_sites(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kr_ga_rows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id UUID NOT NULL REFERENCES kr_analytics_sites(id) ON DELETE CASCADE,
    observed_date DATE,
    metric_name TEXT NOT NULL,
    dimension TEXT,
    dimension_value TEXT,
    metric_value NUMERIC,
    source TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kr_ga_rows_site_date
    ON kr_ga_rows (site_id, observed_date DESC);

CREATE TABLE IF NOT EXISTS kr_ai_mentions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID REFERENCES kr_rank_projects(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    platform TEXT NOT NULL,
    prompt TEXT NOT NULL,
    mention_type TEXT NOT NULL,
    brand TEXT,
    cited_url TEXT,
    competitor TEXT,
    citation JSONB NOT NULL DEFAULT '{}'::jsonb,
    source TEXT NOT NULL,
    tracked_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE kr_rank_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_tracked_keywords ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_competitors ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_rankings ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_alert_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_keyword_lists ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_keyword_list_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_strategies ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_strategy_clusters ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_strategy_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_map_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_gsc_properties ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_gsc_performance ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_analytics_sites ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_analytics_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_ai_mentions ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_urls ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_personal_kd ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_metric_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_map_grid_points ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_map_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_analytics_funnels ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_ga_rows ENABLE ROW LEVEL SECURITY;
