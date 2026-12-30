-- Module 01: add the missing read policy for keyword metric history.
-- This table is keyword-scoped rather than user-scoped. Authenticated Data API
-- users may read history. Writes remain backend-owned. Crawler tables are unchanged.

ALTER TABLE kr_metric_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS kr_metric_history_read ON kr_metric_history;
CREATE POLICY kr_metric_history_read ON kr_metric_history
    FOR SELECT TO authenticated
    USING (true);
