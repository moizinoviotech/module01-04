-- Initial crawler system migration.
-- Apply manually in this order. Do not execute automatically against hosted Supabase.
--
--   1. database/shared/crawler.sql
--   2. database/features/global_crawler.sql
--   3. database/features/site_audit.sql
--
-- From a local psql session:
--   \i database/shared/crawler.sql
--   \i database/features/global_crawler.sql
--   \i database/features/site_audit.sql

\i database/shared/crawler.sql
\i database/features/global_crawler.sql
\i database/features/site_audit.sql
