"""Live unlinked-mention and competitor-prospect harvest.

Uses Ahrefs Content Explorer when the key allows it, then Google mention search
(SerpAPI, then DataForSEO SERP). Fetched pages are kept only when they actually
contain the brand. Competitor prospects come from fetched hrefs plus Ahrefs or
DataForSEO competitor backlinks. Nothing is invented.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from modules.module_02_backlinks.dr_ur.ratings import _host_matches, normalize_domain
from modules.module_02_backlinks.shared.crawler_links import _index_url, store_parsed_links
from modules.module_02_backlinks.shared.discover_backlinks import (
    fetch_dataforseo_backlinks,
    search_external_pages,
)
from shared.crawler.url_normalizer import normalize_url

MAX_BRAND_CANDIDATES = 6
MAX_COMPETITOR_CANDIDATES = 5
MAX_COMPETITORS_LIVE = 2
VERIFY_CONCURRENCY = 3
CACHE_TTL_SECONDS = 6 * 60 * 60

_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def reset_mention_discovery_cache() -> None:
    _CACHE.clear()


def _cache_get(key: str) -> dict[str, Any] | None:
    hit = _CACHE.get(key)
    if not hit:
        return None
    stamp, payload = hit
    if time.monotonic() - stamp > CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return payload


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    _CACHE[key] = (time.monotonic(), payload)


def brand_mention_query(brand: str, domain: str) -> str:
    tracked = normalize_domain(domain)
    name = (brand or "").strip()
    return f'"{name}" -site:{tracked}'


def competitor_mention_query(competitor: str, tracked: str) -> str:
    comp = normalize_domain(competitor)
    host = normalize_domain(tracked)
    return f'"{comp}" -site:{comp} -site:{host}'


async def _index_candidates(urls: list[str]) -> list[dict[str, Any]]:
    if not urls:
        return []
    sem = asyncio.Semaphore(VERIFY_CONCURRENCY)

    async def _run(url: str) -> dict[str, Any]:
        async with sem:
            try:
                return await _index_url(url)
            except Exception as exc:  # noqa: BLE001
                return {
                    "url": url,
                    "ok": False,
                    "reason": f"fetch_error:{exc.__class__.__name__}",
                    "links": [],
                }

    return list(await asyncio.gather(*[_run(url) for url in urls]))


async def harvest_live_unlinked_corpus(
    brand: str,
    domain: str,
    competitors: list[str] | None = None,
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch live mention/competitor pages into the crawler store. Does not invent rows."""
    tracked = normalize_domain(domain)
    brand_name = (brand or "").strip()
    competitor_list = []
    seen: set[str] = set()
    for item in competitors or []:
        host = normalize_domain(item)
        if not host or host == tracked or host in seen:
            continue
        seen.add(host)
        competitor_list.append(host)
        if len(competitor_list) >= MAX_COMPETITORS_LIVE:
            break
    if not tracked or len(brand_name) < 2:
        return {
            "started": False,
            "fetched": 0,
            "fetched_urls": [],
            "message": "Brand and domain are required for live mention search.",
        }
    cache_key = f"{brand_name.lower()}|{tracked}|{'|'.join(competitor_list)}"
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}

    searches: list[dict[str, Any]] = []
    ahrefs_urls: set[str] = set()
    ahrefs_payload: dict[str, Any] = {
        "status": "skipped",
        "candidates": [],
        "stored_competitor_links": 0,
        "message": "Ahrefs mention search was not queried.",
    }
    from modules.module_02_backlinks.ahrefs.client import ahrefs_configured
    from modules.module_02_backlinks.ahrefs.service import harvest_ahrefs_mentions

    if ahrefs_configured():
        try:
            ahrefs_payload = await harvest_ahrefs_mentions(
                brand_name,
                tracked,
                competitor_list,
                limit=MAX_BRAND_CANDIDATES,
            )
        except Exception as exc:  # noqa: BLE001
            ahrefs_payload = {
                "status": "unavailable",
                "candidates": [],
                "stored_competitor_links": 0,
                "message": (
                    f"Ahrefs mention search failed ({exc.__class__.__name__}). "
                    "Google mention search still runs. Rows are not invented."
                ),
            }
        searches.append(
            {
                "kind": "ahrefs_mention",
                "query": ahrefs_payload.get("query"),
                "provider": "ahrefs",
                "status": ahrefs_payload.get("status"),
                "candidates": ahrefs_payload.get("candidates") or [],
                "message": ahrefs_payload.get("message"),
            }
        )

    brand_serp = await search_external_pages(
        brand_mention_query(brand_name, tracked),
        exclude_domains=[tracked],
        limit=MAX_BRAND_CANDIDATES,
    )
    searches.append({"kind": "brand_mention", **brand_serp})
    if not brand_serp.get("candidates"):
        fallback = await search_external_pages(
            f'"{tracked}" -site:{tracked}',
            exclude_domains=[tracked],
            limit=MAX_BRAND_CANDIDATES,
        )
        searches.append({"kind": "domain_mention", **fallback})

    for competitor in competitor_list:
        serp = await search_external_pages(
            competitor_mention_query(competitor, tracked),
            exclude_domains=[tracked, competitor],
            limit=MAX_COMPETITOR_CANDIDATES,
        )
        searches.append({"kind": "competitor_mention", "competitor": competitor, **serp})

    queued: list[str] = []
    seen_urls: set[str] = set()
    for search in searches:
        for url in search.get("candidates") or []:
            key = normalize_url(url) or url
            if not key or key in seen_urls:
                continue
            seen_urls.add(key)
            queued.append(url)
            if search.get("kind") == "ahrefs_mention":
                ahrefs_urls.add(key.rstrip("/"))

    indexed = await _index_candidates(queued)
    fetched_urls = [str(item.get("url") or "") for item in indexed if item.get("ok")]
    for item in indexed:
        if not item.get("ok"):
            continue
        source = str(item.get("url") or "")
        links = item.get("links") or []
        for competitor in competitor_list:
            matching = [row for row in links if _host_matches(str(row.get("url") or ""), competitor)]
            if matching:
                source_key = (normalize_url(source) or source).rstrip("/")
                await store_parsed_links(
                    source,
                    matching,
                    only_domain=competitor,
                    limit=50,
                    discovery_source="ahrefs_api" if source_key in ahrefs_urls else "live_serp",
                )

    index_rows: list[dict[str, Any]] = []
    for competitor in competitor_list:
        index_rows.append(
            {
                "competitor": competitor,
                **(await fetch_dataforseo_backlinks(competitor)),
            }
        )

    fetched = len(fetched_urls)
    index_stored = sum(int(row.get("stored_links") or 0) for row in index_rows)
    ahrefs_stored = int(ahrefs_payload.get("stored_competitor_links") or 0)
    providers = sorted({str(row.get("provider") or "") for row in searches if row.get("provider") and row.get("provider") != "none"})
    if fetched or index_stored or ahrefs_stored:
        extra = []
        if ahrefs_stored:
            extra.append(f"{ahrefs_stored} competitor backlink(s) from Ahrefs")
        if index_stored:
            extra.append(f"{index_stored} competitor backlink(s) from DataForSEO")
        message = (
            f"Live search indexed {fetched} page(s)"
            + (f" via {', '.join(providers)}" if providers else "")
            + (f" and stored {', '.join(extra)}" if extra else "")
            + ". Mentions stay empty unless the fetched page actually contains the brand. Nothing is invented."
        )
    else:
        live_messages = [str(row.get("message") or "") for row in searches if row.get("message")]
        message = (
            live_messages[0]
            if live_messages
            else "Live search returned no external pages. Crawler-indexed pages are still scanned. Nothing is invented."
        )
    payload = {
        "started": True,
        "cached": False,
        "brand": brand_name,
        "domain": tracked,
        "competitors": competitor_list,
        "searches": [
            {
                "kind": row.get("kind"),
                "query": row.get("query"),
                "provider": row.get("provider"),
                "status": row.get("status"),
                "candidates": len(row.get("candidates") or []),
                "competitor": row.get("competitor"),
                "message": row.get("message"),
            }
            for row in searches
        ],
        "fetched": fetched,
        "fetched_urls": fetched_urls,
        "ahrefs_urls": sorted(ahrefs_urls),
        "ahrefs": {
            "status": ahrefs_payload.get("status"),
            "query": ahrefs_payload.get("query"),
            "candidates": len(ahrefs_payload.get("candidates") or []),
            "stored_competitor_links": ahrefs_stored,
            "message": ahrefs_payload.get("message"),
        },
        "pages_failed": sum(1 for item in indexed if not item.get("ok")),
        "index": [
            {
                "competitor": row.get("competitor"),
                "status": row.get("status"),
                "stored_links": int(row.get("stored_links") or 0),
                "message": row.get("message"),
            }
            for row in index_rows
        ],
        "message": message,
    }
    _cache_set(cache_key, payload)
    return payload
