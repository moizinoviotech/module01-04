"""Read-only Module 01 adapter for shared crawler data.

The shared crawler remains in backend/shared/crawler. Module 01 never writes
crawler tables, starts crawls, or changes crawler APIs.
"""
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.adapter import (
    CrawlerAdapter,
    get_crawler_adapter,
)

__all__ = ["CrawlerAdapter", "get_crawler_adapter"]
