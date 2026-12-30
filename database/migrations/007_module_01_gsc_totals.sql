-- Module 01: persist imported GSC property totals so hidden/anonymized query
-- gaps remain available after import. Crawler tables are unchanged.

ALTER TABLE kr_gsc_properties
    ADD COLUMN IF NOT EXISTS last_total_clicks INTEGER,
    ADD COLUMN IF NOT EXISTS last_total_impressions INTEGER;
