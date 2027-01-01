"""Bounded crawl harvest shared by Authority, gap recheck, and reports.

Live app always crawls. Pytest only crawls when MappingFetcher is installed,
so seeded-store tests do not hit the open web.
"""
from __future__ import annotations

import os
from typing import Any

from modules.module_02_backlinks.dr_ur.ratings import normalize_domain
from modules.module_02_backlinks.shared.crawler_links import crawl_domain_links
from shared.crawler.runtime import get_fetcher

MAX_COMPETITORS = 2


def network_harvest_allowed() -> bool:
    """True for the live app, or for tests that installed MappingFetcher."""
    try:
        fetcher = get_fetcher("audit")
    except Exception:
        fetcher = None
    if type(fetcher).__name__ == "MappingFetcher":
        return True
    return not os.getenv("PYTEST_CURRENT_TEST")


async def harvest_indexed_links(
    domain: str,
    *,
    competitors: list[str] | None = None,
    discover: bool = False,
    start_url: str | None = None,
) -> dict[str, Any]:
    """Crawl the tracked domain (and up to two competitors). Optionally discover backlinks."""
    tracked = normalize_domain(domain or start_url or "")
    if not tracked:
        return {
            "harvested": False,
            "reason": "missing_domain",
            "crawls": [],
            "discovery": None,
        }
    if not network_harvest_allowed():
        return {
            "harvested": False,
            "reason": "live_network_skipped_in_tests",
            "crawls": [],
            "discovery": None,
        }
    crawls = [await crawl_domain_links(tracked, start_url=start_url)]
    names = []
    for raw in competitors or []:
        name = normalize_domain(raw)
        if name and name != tracked and name not in names:
            names.append(name)
        if len(names) >= MAX_COMPETITORS:
            break
    for name in names:
        crawls.append(await crawl_domain_links(name))
    discovery = None
    if discover:
        from modules.module_02_backlinks.shared.discover_backlinks import discover_backlinks

        try:
            discovery = await discover_backlinks(tracked, page_url=start_url)
        except Exception as exc:  # noqa: BLE001
            discovery = {
                "started": False,
                "domain": tracked,
                "verified_links": 0,
                "message": (
                    f"Backlink discovery failed ({exc.__class__.__name__}). "
                    "Links stay empty and are not invented."
                ),
            }
    return {
        "harvested": True,
        "domain": tracked,
        "crawls": crawls,
        "discovery": discovery,
        "pages_indexed": sum(int(item.get("pages_indexed") or 0) for item in crawls),
        "stored_links": sum(int(item.get("stored_links") or 0) for item in crawls),
        "tavily": (crawls[0] or {}).get("tavily") if crawls else None,
        "performance": (crawls[0] or {}).get("performance") if crawls else None,
    }
