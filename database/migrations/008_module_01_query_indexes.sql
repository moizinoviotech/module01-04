-- Module 01: non-destructive indexes for keyword listing and metric filters.
-- Crawler tables and existing rows are unchanged.

CREATE INDEX IF NOT EXISTS idx_ke_keywords_market_language_normalized
    ON ke_keywords (market, language, normalized_keyword);

CREATE INDEX IF NOT EXISTS idx_ke_keyword_metrics_difficulty
    ON ke_keyword_metrics (difficulty);

CREATE INDEX IF NOT EXISTS idx_ke_keyword_metrics_volume
    ON ke_keyword_metrics (search_volume);

CREATE INDEX IF NOT EXISTS idx_ke_keyword_metrics_cpc
    ON ke_keyword_metrics (cpc);
