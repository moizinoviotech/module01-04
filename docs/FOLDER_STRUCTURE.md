# Folder Structure

```text
ahrefs-clone/
├── backend/
│   ├── main.py, config.py, requirements.txt, .env, .env.example
│   ├── shared/
│   │   ├── database/      (connection.py, queries.py)
│   │   ├── crawler/       (fetcher, parser, url discovery/normalizer, robots, scheduler, crawl manager)
│   │   ├── data_manager/  (data_checker, duplicate_checker, freshness, incremental_update, data_reuse)
│   │   ├── security/      (authentication, permissions, validation, rate_limit)
│   │   ├── jobs/          (job_manager, worker, scheduler)
│   │   └── utilities/     (logger, cache, helpers, constants)
│   └── features/          (auth, projects, site_explorer, site_audit, backlinks,
│                           keywords_explorer, rank_tracker, content_explorer,
│                           content_gap, link_intersect, traffic_explorer,
│                           brand_radar, web_analytics, bot_analytics, gsc_insights,
│                           local_seo, social_media, ai_content, dashboards,
│                           reports, seo_tools, admin)
├── frontend/              (existing React app – unchanged)
├── database/
│   ├── schema.sql
│   ├── shared/*.sql
│   ├── features/*.sql
│   ├── functions/, indexes/, policies/, migrations/
├── tests/                 (test_auth.py, test_projects.py, test_database.py,
│                           test_crawler.py, test_data_reuse.py, features/)
└── docs/                  (overview, structure, database, data sharing, API, setup)
```

Each feature folder contains `routes.py` (FastAPI `APIRouter`) plus one module per sub-feature.
