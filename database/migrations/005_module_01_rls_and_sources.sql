-- Module 01: extra source tables, map keyword support, and RLS policies.
-- Backend connections use the database owner and continue to work because
-- FORCE ROW LEVEL SECURITY is not enabled. Data API roles cannot read private rows.

ALTER TABLE kr_map_projects
    ADD COLUMN IF NOT EXISTS keywords JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE kr_cannibal_cases
    DROP CONSTRAINT IF EXISTS kr_cannibal_cases_domain_normalized_keyword_key;
ALTER TABLE kr_cannibal_cases
    ADD CONSTRAINT kr_cannibal_cases_user_domain_keyword_key
    UNIQUE (user_id, domain, normalized_keyword);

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

ALTER TABLE kr_ga_rows ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_urls ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_cannibal_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_personal_kd ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_metric_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_map_grid_points ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_map_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE kr_analytics_funnels ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE
    kr_rank_projects, kr_tracked_keywords, kr_competitors, kr_rankings,
    kr_alerts, kr_alert_events, kr_keyword_lists, kr_keyword_list_items,
    kr_strategies, kr_strategy_clusters, kr_strategy_items, kr_metric_history,
    kr_personal_kd, kr_cannibal_cases, kr_cannibal_urls, kr_cannibal_history,
    kr_map_projects, kr_map_grid_points, kr_map_results, kr_gsc_properties,
    kr_gsc_performance, kr_analytics_sites, kr_analytics_events, kr_analytics_funnels,
    kr_ai_mentions, kr_ga_rows
FROM anon;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    kr_rank_projects, kr_tracked_keywords, kr_competitors, kr_rankings,
    kr_alerts, kr_alert_events, kr_keyword_lists, kr_keyword_list_items,
    kr_strategies, kr_strategy_clusters, kr_strategy_items, kr_metric_history,
    kr_personal_kd, kr_cannibal_cases, kr_cannibal_urls, kr_cannibal_history,
    kr_map_projects, kr_map_grid_points, kr_map_results, kr_gsc_properties,
    kr_gsc_performance, kr_analytics_sites, kr_analytics_events, kr_analytics_funnels,
    kr_ai_mentions, kr_ga_rows
TO authenticated;

DROP POLICY IF EXISTS kr_rank_projects_owner ON kr_rank_projects;
CREATE POLICY kr_rank_projects_owner ON kr_rank_projects
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_keyword_lists_owner ON kr_keyword_lists;
CREATE POLICY kr_keyword_lists_owner ON kr_keyword_lists
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_strategies_owner ON kr_strategies;
CREATE POLICY kr_strategies_owner ON kr_strategies
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_personal_kd_owner ON kr_personal_kd;
CREATE POLICY kr_personal_kd_owner ON kr_personal_kd
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_cannibal_cases_owner ON kr_cannibal_cases;
CREATE POLICY kr_cannibal_cases_owner ON kr_cannibal_cases
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_map_projects_owner ON kr_map_projects;
CREATE POLICY kr_map_projects_owner ON kr_map_projects
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_gsc_properties_owner ON kr_gsc_properties;
CREATE POLICY kr_gsc_properties_owner ON kr_gsc_properties
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_analytics_sites_owner ON kr_analytics_sites;
CREATE POLICY kr_analytics_sites_owner ON kr_analytics_sites
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_ai_mentions_owner ON kr_ai_mentions;
CREATE POLICY kr_ai_mentions_owner ON kr_ai_mentions
    FOR ALL TO authenticated
    USING (user_id = (SELECT auth.uid()))
    WITH CHECK (user_id = (SELECT auth.uid()));

DROP POLICY IF EXISTS kr_tracked_keywords_owner ON kr_tracked_keywords;
CREATE POLICY kr_tracked_keywords_owner ON kr_tracked_keywords
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_tracked_keywords.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_tracked_keywords.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_competitors_owner ON kr_competitors;
CREATE POLICY kr_competitors_owner ON kr_competitors
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_competitors.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_competitors.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_rankings_owner ON kr_rankings;
CREATE POLICY kr_rankings_owner ON kr_rankings
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_rankings.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_rankings.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_alerts_owner ON kr_alerts;
CREATE POLICY kr_alerts_owner ON kr_alerts
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_alerts.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_alerts.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_alert_events_owner ON kr_alert_events;
CREATE POLICY kr_alert_events_owner ON kr_alert_events
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_alert_events.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_rank_projects p
        WHERE p.id = kr_alert_events.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_keyword_list_items_owner ON kr_keyword_list_items;
CREATE POLICY kr_keyword_list_items_owner ON kr_keyword_list_items
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_keyword_lists l
        WHERE l.id = kr_keyword_list_items.list_id AND l.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_keyword_lists l
        WHERE l.id = kr_keyword_list_items.list_id AND l.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_strategy_clusters_owner ON kr_strategy_clusters;
CREATE POLICY kr_strategy_clusters_owner ON kr_strategy_clusters
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_strategies s
        WHERE s.id = kr_strategy_clusters.strategy_id AND s.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_strategies s
        WHERE s.id = kr_strategy_clusters.strategy_id AND s.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_strategy_items_owner ON kr_strategy_items;
CREATE POLICY kr_strategy_items_owner ON kr_strategy_items
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_strategy_clusters c
        JOIN kr_strategies s ON s.id = c.strategy_id
        WHERE c.id = kr_strategy_items.cluster_id AND s.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_strategy_clusters c
        JOIN kr_strategies s ON s.id = c.strategy_id
        WHERE c.id = kr_strategy_items.cluster_id AND s.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_cannibal_urls_owner ON kr_cannibal_urls;
CREATE POLICY kr_cannibal_urls_owner ON kr_cannibal_urls
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_cannibal_cases c
        WHERE c.id = kr_cannibal_urls.case_id AND c.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_cannibal_cases c
        WHERE c.id = kr_cannibal_urls.case_id AND c.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_cannibal_history_owner ON kr_cannibal_history;
CREATE POLICY kr_cannibal_history_owner ON kr_cannibal_history
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_cannibal_cases c
        WHERE c.id = kr_cannibal_history.case_id AND c.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_cannibal_cases c
        WHERE c.id = kr_cannibal_history.case_id AND c.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_map_grid_points_owner ON kr_map_grid_points;
CREATE POLICY kr_map_grid_points_owner ON kr_map_grid_points
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_map_projects p
        WHERE p.id = kr_map_grid_points.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_map_projects p
        WHERE p.id = kr_map_grid_points.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_map_results_owner ON kr_map_results;
CREATE POLICY kr_map_results_owner ON kr_map_results
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_map_projects p
        WHERE p.id = kr_map_results.project_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_map_projects p
        WHERE p.id = kr_map_results.project_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_gsc_performance_owner ON kr_gsc_performance;
CREATE POLICY kr_gsc_performance_owner ON kr_gsc_performance
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_gsc_properties p
        WHERE p.id = kr_gsc_performance.property_id AND p.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_gsc_properties p
        WHERE p.id = kr_gsc_performance.property_id AND p.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_analytics_events_owner ON kr_analytics_events;
CREATE POLICY kr_analytics_events_owner ON kr_analytics_events
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_analytics_events.site_id AND s.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_analytics_events.site_id AND s.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_analytics_funnels_owner ON kr_analytics_funnels;
CREATE POLICY kr_analytics_funnels_owner ON kr_analytics_funnels
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_analytics_funnels.site_id AND s.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_analytics_funnels.site_id AND s.user_id = (SELECT auth.uid())
    ));

DROP POLICY IF EXISTS kr_ga_rows_owner ON kr_ga_rows;
CREATE POLICY kr_ga_rows_owner ON kr_ga_rows
    FOR ALL TO authenticated
    USING (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_ga_rows.site_id AND s.user_id = (SELECT auth.uid())
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM kr_analytics_sites s
        WHERE s.id = kr_ga_rows.site_id AND s.user_id = (SELECT auth.uid())
    ));
