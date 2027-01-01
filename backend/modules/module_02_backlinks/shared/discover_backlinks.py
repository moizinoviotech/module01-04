"""Discover measured external backlinks.

Approaches used, in order:
1. Google mention search (`"domain" -site:domain`) via SerpAPI, then DataForSEO SERP.
2. Fetch each candidate page and keep only real `<a href>` links to the target.
3. DataForSEO Backlinks index (small live list, cached). Not Ahrefs DR/UR.

Mentions without an href are not stored as backlinks. Nothing is invented.
"""
from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    DataForSeoApiError,
    _post_dataforseo,
    dataforseo_configured,
)
from modules.module_01_keyword_research.shared_services.live_serp import live_google_organic
from modules.module_01_keyword_research.shared_services.serpapi import serpapi_configured
from modules.module_02_backlinks.dr_ur.ratings import (
    _host_matches,
    _score_from_counts,
    hostname_of,
    normalize_domain,
    normalize_page,
)
from modules.module_02_backlinks.shared.crawler_links import _index_url, store_parsed_links
from shared.crawler.url_normalizer import normalize_url

DATAFORSEO_BACKLINKS_URL = "https://api.dataforseo.com/v3/backlinks/backlinks/live"
MAX_SERP_CANDIDATES = 5
MAX_INDEX_BACKLINKS = 20
CACHE_TTL_SECONDS = 6 * 60 * 60
VERIFY_CONCURRENCY = 3

_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def reset_backlink_discovery_cache() -> None:
    _CACHE.clear()


def _skip_dataforseo_backlinks() -> bool:
    return os.getenv("DATAFORSEO_SKIP_BACKLINKS", "").strip().lower() in {"1", "true", "yes", "on"}


def mention_query(domain: str) -> str:
    tracked = normalize_domain(domain)
    return f'"{tracked}" -site:{tracked}'


def _cache_get(domain: str) -> dict[str, Any] | None:
    hit = _CACHE.get(domain)
    if not hit:
        return None
    stamp, payload = hit
    if time.monotonic() - stamp > CACHE_TTL_SECONDS:
        _CACHE.pop(domain, None)
        return None
    return payload


def _cache_set(domain: str, payload: dict[str, Any]) -> None:
    _CACHE[domain] = (time.monotonic(), payload)


def _candidate_urls(
    organic: list[dict[str, Any]],
    *,
    exclude_domains: list[str] | None = None,
    limit: int = MAX_SERP_CANDIDATES,
) -> list[str]:
    blocked = [normalize_domain(item) for item in (exclude_domains or []) if normalize_domain(item)]
    cap = max(1, min(int(limit or MAX_SERP_CANDIDATES), 10))
    urls: list[str] = []
    seen: set[str] = set()
    for row in organic:
        raw = str(row.get("url") or "").strip()
        url = normalize_url(raw) or raw
        if not url or url in seen:
            continue
        if any(_host_matches(url, domain) for domain in blocked):
            continue
        seen.add(url)
        urls.append(url)
        if len(urls) >= cap:
            break
    return urls


async def search_external_pages(
    query: str,
    *,
    exclude_domains: list[str] | None = None,
    limit: int = MAX_SERP_CANDIDATES,
) -> dict[str, Any]:
    """Live Google organic URLs excluding named domains. Never invents results."""
    text = (query or "").strip()
    if not text:
        return {
            "status": "unavailable",
            "provider": "none",
            "query": "",
            "candidates": [],
            "organic_count": 0,
            "message": "Search query is required. Candidates stay empty and are not invented.",
        }
    started = time.monotonic()
    try:
        payload = await live_google_organic(text, num=max(10, int(limit or 10)))
    except Exception as exc:  # noqa: BLE001
        payload = {
            "status": "unavailable",
            "provider": "none",
            "query": text,
            "organic_results": [],
            "message": f"Mention search failed ({exc}). Candidates stay empty and are not invented.",
        }
    serp_ms = round((time.monotonic() - started) * 1000, 1)
    organic = list(payload.get("organic_results") or [])
    candidates = _candidate_urls(organic, exclude_domains=exclude_domains, limit=limit)
    tavily_info: dict[str, Any] | None = None
    from shared.tavily import compare_timing, tavily_enabled, tavily_search

    if tavily_enabled():
        tavily_info = await tavily_search(
            text,
            max_results=limit,
            exclude_domains=exclude_domains,
        )
        extra = _candidate_urls(
            [{"url": url} for url in (tavily_info.get("urls") or [])],
            exclude_domains=exclude_domains,
            limit=max(int(limit or MAX_SERP_CANDIDATES), 10),
        )
        for url in extra:
            if url not in candidates:
                candidates.append(url)
            if len(candidates) >= max(int(limit or MAX_SERP_CANDIDATES), 10):
                break
    compare = compare_timing(crawler_ms=serp_ms, tavily_ms=(tavily_info or {}).get("ms"))
    status = "available" if candidates else (payload.get("status") or "unavailable")
    info = payload.get("search_information") if isinstance(payload.get("search_information"), dict) else {}
    total_results = info.get("total_results")
    try:
        total_results = int(total_results) if total_results is not None else None
    except (TypeError, ValueError):
        total_results = None
    provider = payload.get("provider") or "none"
    if provider in {None, "none"} and (tavily_info or {}).get("urls"):
        provider = "tavily"
    message = None if candidates else (
        payload.get("message")
        or (tavily_info or {}).get("message")
        or "Mention search returned no external pages. Candidates stay empty and are not invented."
    )
    if tavily_info and tavily_info.get("ms") is not None:
        extra_note = (
            f" Tavily search {tavily_info.get('ms')} ms vs SERP {serp_ms} ms"
            + (f" ({compare.get('faster')} faster)." if compare.get("faster") else ".")
        )
        message = (message or "Candidate pages found.") + extra_note
    return {
        "status": status,
        "provider": provider,
        "query": text,
        "candidates": candidates,
        "organic_results": organic,
        "organic_count": len(organic),
        "total_results": total_results,
        "tavily": tavily_info,
        "performance": compare,
        "message": message,
    }


async def _serp_candidates(domain: str) -> dict[str, Any]:
    return await search_external_pages(
        mention_query(domain),
        exclude_domains=[domain],
        limit=MAX_SERP_CANDIDATES,
    )


async def _verify_candidate(url: str, domain: str) -> dict[str, Any]:
    result = await _index_url(url)
    source = str(result.get("url") or url)
    links = result.get("links") or []
    matching = [item for item in links if _host_matches(str(item.get("url") or ""), domain)]
    stored = 0
    if matching:
        stored = await store_parsed_links(
            source,
            matching,
            only_domain=domain,
            limit=50,
            discovery_source="verified_href",
        )
    return {
        "url": source,
        "ok": bool(result.get("ok")),
        "reason": result.get("reason"),
        "verified_links": stored,
        "mention_only": bool(result.get("ok") and stored <= 0),
    }


async def _verify_candidates(domain: str, candidates: list[str]) -> dict[str, Any]:
    if not candidates:
        return {"verified_links": 0, "mention_only": 0, "failed": 0, "pages": []}
    sem = asyncio.Semaphore(VERIFY_CONCURRENCY)

    async def _run(url: str) -> dict[str, Any]:
        async with sem:
            try:
                return await _verify_candidate(url, domain)
            except Exception as exc:  # noqa: BLE001
                return {
                    "url": url,
                    "ok": False,
                    "reason": f"verify_error:{exc.__class__.__name__}",
                    "verified_links": 0,
                    "mention_only": False,
                }

    pages = await asyncio.gather(*[_run(url) for url in candidates])
    return {
        "verified_links": sum(int(page.get("verified_links") or 0) for page in pages),
        "mention_only": sum(1 for page in pages if page.get("mention_only")),
        "failed": sum(1 for page in pages if not page.get("ok")),
        "pages": list(pages),
    }


def parse_dataforseo_backlinks(payload: Any, domain: str) -> list[dict[str, Any]]:
    """Normalize DataForSEO Backlinks items. Never invents rows."""
    rows: list[dict[str, Any]] = []
    tasks = payload.get("tasks") if isinstance(payload, dict) else payload
    if not isinstance(tasks, list):
        return rows
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for result in task.get("result") or []:
            items = result.get("items") if isinstance(result, dict) else None
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                source = str(item.get("url_from") or "").strip()
                target = str(item.get("url_to") or "").strip()
                if not source or not target:
                    continue
                if _host_matches(source, domain) or not _host_matches(target, domain):
                    continue
                dofollow = item.get("dofollow")
                nofollow = item.get("nofollow")
                if nofollow is None and dofollow is not None:
                    nofollow = not bool(dofollow)
                rows.append(
                    {
                        "url": target,
                        "target_url": target,
                        "anchor_text": item.get("anchor"),
                        "rel": "nofollow" if nofollow else None,
                        "nofollow": bool(nofollow),
                        "is_internal": False,
                        "source_url": source,
                        "discovery_source": "dataforseo_backlinks",
                    }
                )
                if len(rows) >= MAX_INDEX_BACKLINKS:
                    return rows
    return rows


async def fetch_dataforseo_backlinks(domain: str) -> dict[str, Any]:
    tracked = normalize_domain(domain)
    if not tracked:
        return {"status": "skipped", "items": [], "message": "Domain is required."}
    if _skip_dataforseo_backlinks() or not dataforseo_configured():
        return {
            "status": "skipped",
            "items": [],
            "message": "DataForSEO Backlinks index was not queried.",
        }
    try:
        payload = await _post_dataforseo(
            DATAFORSEO_BACKLINKS_URL,
            {
                "target": tracked,
                "limit": MAX_INDEX_BACKLINKS,
                "mode": "one_per_domain",
                "exclude_internal_backlinks": True,
            },
        )
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "items": [],
            "message": (
                "DataForSEO Backlinks is unavailable "
                f"({exc}). Index rows stay empty and are not invented."
            ),
        }
    items = parse_dataforseo_backlinks(payload, tracked)
    stored = 0
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        grouped.setdefault(str(item["source_url"]), []).append(item)
    for source, links in grouped.items():
        stored += await store_parsed_links(
            source,
            links,
            only_domain=tracked,
            limit=MAX_INDEX_BACKLINKS,
            discovery_source="dataforseo_backlinks",
        )
    return {
        "status": "available" if items else "unavailable",
        "items": items,
        "stored_links": stored,
        "message": None if items else (
            "DataForSEO returned no backlinks for this domain. Rows stay empty and are not invented."
        ),
    }


def _organic_url_position(organic: list[dict[str, Any]], page_url: str) -> int | None:
    wanted = (normalize_url(page_url) or page_url).rstrip("/").lower()
    if not wanted:
        return None
    for row in organic:
        raw = str(row.get("url") or "")
        current = (normalize_url(raw) or raw).rstrip("/").lower()
        if current == wanted:
            try:
                return int(row.get("position"))
            except (TypeError, ValueError):
                return None
    return None


def _serp_domain_presence(serp: dict[str, Any], verified: dict[str, Any]) -> dict[str, Any]:
    referring: set[str] = set()
    inbound = 0
    for page in verified.get("pages") or []:
        count = int(page.get("verified_links") or 0)
        if count <= 0:
            continue
        inbound += count
        host = hostname_of(str(page.get("url") or ""))
        if host:
            referring.add(host)
    score = _score_from_counts(len(referring), inbound, inbound) if inbound else None
    provider = serp.get("provider") if serp.get("provider") not in {None, "none"} else None
    has_signal = score is not None or serp.get("total_results") is not None or int(serp.get("organic_count") or 0) > 0
    return {
        "metric": "serp_domain_presence",
        "score": score,
        "status": "estimated" if score is not None else ("available" if has_signal else "unavailable"),
        "provider": provider,
        "scale": "0-100",
        "observed_at": None,
        "licensed": False,
        "method": "serpapi_mention_href_v1",
        "signals": {
            "query": serp.get("query"),
            "total_results": serp.get("total_results"),
            "organic_count": serp.get("organic_count") or 0,
            "verified_links": inbound,
            "referring_domains": len(referring),
        },
        "disclaimer": (
            "SERP domain presence uses Google mention search (SerpAPI first) and live-verified hrefs. "
            "It is not Ahrefs Domain Rating and not a Google metric."
        ),
    }


async def _serp_url_presence(page_url: str | None, domain: str) -> dict[str, Any]:
    page = normalize_page(page_url) if page_url else None
    empty = {
        "metric": "serp_url_presence",
        "score": None,
        "status": "unavailable",
        "provider": None,
        "scale": "SERP position",
        "observed_at": None,
        "licensed": False,
        "method": "serpapi_url_lookup_v1",
        "signals": {"query": page, "position": None},
        "disclaimer": (
            "SERP URL presence is the Google organic position for this URL via SerpAPI. "
            "It is not Ahrefs URL Rating."
        ),
    }
    if not page:
        return empty
    try:
        payload = await live_google_organic(page, num=10)
    except Exception as exc:  # noqa: BLE001
        empty["message"] = f"URL SERP lookup failed ({exc}). Position stays empty and is not invented."
        return empty
    organic = list(payload.get("organic_results") or [])
    position = _organic_url_position(organic, page)
    if position is None:
        empty["provider"] = payload.get("provider") if payload.get("provider") not in {None, "none"} else None
        empty["signals"]["organic_count"] = len(organic)
        empty["message"] = (
            payload.get("message")
            or "This URL did not appear in the live Google organic results. Position stays empty and is not invented."
        )
        return empty
    return {
        "metric": "serp_url_presence",
        "score": position,
        "status": "available",
        "provider": payload.get("provider") or "serpapi",
        "scale": "SERP position",
        "observed_at": None,
        "licensed": False,
        "method": "serpapi_url_lookup_v1",
        "signals": {
            "query": page,
            "position": position,
            "organic_count": len(organic),
        },
        "disclaimer": (
            "SERP URL presence is the Google organic position for this URL via SerpAPI. "
            "It is not Ahrefs URL Rating."
        ),
    }


async def discover_backlinks(
    domain: str,
    *,
    page_url: str | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Find measured external backlinks for a domain. Does not invent Ahrefs DR/UR."""
    tracked = normalize_domain(domain)
    page = normalize_page(page_url) if page_url else None
    cache_key = f"{tracked}|{page or ''}"
    if not tracked:
        return {
            "started": False,
            "domain": "",
            "verified_links": 0,
            "message": "Enter a domain to discover backlinks.",
        }
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}
    serp = await _serp_candidates(tracked)
    verified = await _verify_candidates(tracked, list(serp.get("candidates") or []))
    if serpapi_configured():
        index = {
            "status": "skipped",
            "stored_links": 0,
            "message": "SerpAPI is configured, so DataForSEO Backlinks index was skipped.",
        }
    else:
        index = await fetch_dataforseo_backlinks(tracked)
    verified_count = int(verified.get("verified_links") or 0)
    index_count = int(index.get("stored_links") or 0)
    total = verified_count + index_count
    url_presence = await _serp_url_presence(page, tracked)
    domain_presence = _serp_domain_presence(serp, verified)
    if total:
        message = (
            f"Found {total} measured backlink(s): {verified_count} live-verified href(s) "
            f"from {serp.get('provider') or 'SERP'} mention search"
            + (f" and {index_count} DataForSEO index row(s)" if index_count else "")
            + ". This is not Ahrefs DR/UR."
        )
    else:
        message = (
            "No measured external backlinks yet. SerpAPI mention-search pages are fetched and "
            "kept only when they contain a real href to this domain. Ahrefs DR/UR stay empty. "
            "Links are not invented."
        )
    payload = {
        "started": True,
        "domain": tracked,
        "url": page,
        "cached": False,
        "query": serp.get("query"),
        "serp": {
            "status": serp.get("status"),
            "provider": serp.get("provider"),
            "candidates": len(serp.get("candidates") or []),
            "organic_count": serp.get("organic_count") or 0,
            "total_results": serp.get("total_results"),
            "message": serp.get("message"),
            "tavily": serp.get("tavily"),
        },
        "tavily": serp.get("tavily"),
        "performance": serp.get("performance"),
        "verified_links": verified_count,
        "mention_only": int(verified.get("mention_only") or 0),
        "index": {
            "status": index.get("status"),
            "stored_links": index_count,
            "message": index.get("message"),
        },
        "serp_domain_presence": domain_presence,
        "serp_url_presence": url_presence,
        "pages": verified.get("pages") or [],
        "message": message,
    }
    _cache_set(cache_key, payload)
    return payload
