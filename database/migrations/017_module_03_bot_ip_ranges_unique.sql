-- Googlebot and Google-Extended share one official JSON source, so uniqueness
-- must include crawler_name.

ALTER TABLE ta_bot_ip_ranges DROP CONSTRAINT IF EXISTS ta_bot_ip_ranges_unique;
ALTER TABLE ta_bot_ip_ranges
    ADD CONSTRAINT ta_bot_ip_ranges_unique UNIQUE (source_url, crawler_name, cidr);
