# Data Sharing

Features read the same crawled pages and links instead of recrawling for every screen.

## Principles

1. **Crawler store is the source of truth** — `domains`, `urls`, `pages`, and `links` hold fetched HTML and the link graph.
2. **Modules derive views** — Module 01 extracts keywords from indexed pages. Module 02 classifies internal/outbound/inbound links from that graph.
3. **Reuse before crawl** — Domain Rating crawl and backlink-gap recheck harvest the existing index first, then crawl only when needed.
4. **Licensed APIs stay optional** — SerpAPI, DataForSEO, Ahrefs, GSC, GA, and Gemini write into module tables when configured. Missing credentials leave metrics empty.

## Data flow

```text
crawler  ->  shared pages/links  ->  Module 01 / Module 02  ->  API  ->  UI
optional APIs  ->  same module tables (never invented numbers)
```
