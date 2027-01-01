# Folder Structure

```text
ahrefs-1/
├── backend/
│   ├── main.py, config.py, requirements.txt, .env.example
│   ├── shared/
│   │   ├── crawler/       (fetcher, parser, store, robots, scheduler, renderer)
│   │   ├── database/      (connection.py)
│   │   └── security/      (authentication, crawler admin)
│   ├── features/
│   │   ├── global_crawler/
│   │   └── site_audit/
│   └── modules/
│       ├── module_01_keyword_research/
│       └── module_02_backlinks/
├── frontend/              (Vite + React)
├── database/
│   ├── schema.sql
│   ├── shared/crawler.sql
│   ├── features/          (module + crawler SQL)
│   └── migrations/
├── tests/
└── docs/
```
