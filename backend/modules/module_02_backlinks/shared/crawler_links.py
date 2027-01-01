"""Bounded crawler harvest for Module 02 backlink surfaces.

Uses the shared crawler store, parser, and fetcher. Does not crawl the open web
for unknown backlinks and does not invent Ahrefs DR/UR.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from modules.module_02_backlinks.dr_ur.ratings import _host_matches, normalize_domain
from shared.crawler.models import FetchResult
from shared.crawler.parser import parse_html
from shared.crawler.runtime import get_fetcher
from shared.crawler.safety import hostname_is_blocked, is_public_ip, resolve_hostname
from shared.crawler.store import get_store
from shared.crawler.url_normalizer import hostname_of, normalize_url

MAX_PAGES = 2
MAX_LINKS_PER_PAGE = 12
WAIT_SECONDS = 16.0
FETCH_SECONDS = 8.0
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
_SKIP_SUFFIXES = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".zip",
    ".css",
    ".js",
    ".xml",
    ".json",
    ".mp4",
    ".mp3",
)


def _link_url(link: Any) -> str:
    if isinstance(link, dict):
        return str(link.get("url") or "")
    return str(getattr(link, "url", "") or "")


def _link_field(link: Any, name: str, default: Any = None) -> Any:
    if isinstance(link, dict):
        return link.get(name, default)
    return getattr(link, name, default)


def _crawlable(url: str) -> bool:
    path = (urlparse(url).path or "/").lower()
    return not any(path.endswith(suffix) for suffix in _SKIP_SUFFIXES)


def resolve_start_url(domain: str | None, url: str | None = None) -> str | None:
    """Use the pasted page URL when present; otherwise the domain homepage."""
    for raw in (url, domain):
        text = (raw or "").strip()
        if not text:
            continue
        if "://" in text or "/" in text.strip("/"):
            if "://" not in text:
                text = f"https://{text}"
            return normalize_url(text) or text
    tracked = normalize_domain(domain or url or "")
    return f"https://{tracked}/" if tracked else None


def _dns_lookup(host: str, timeout: float = 5.0) -> list[str]:
    box: dict[str, Any] = {}

    def _run() -> None:
        try:
            box["ips"] = resolve_hostname(host)
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc

    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise TimeoutError("dns_timeout")
    if box.get("error"):
        raise box["error"]
    return list(box.get("ips") or [])


def _blocking_fetch(url: str) -> FetchResult:
    """Fetch off the event loop so DNS cannot freeze FastAPI."""
    host = hostname_of(url) or urlparse(url).hostname or ""
    if not host or hostname_is_blocked(host):
        return FetchResult(requested_url=url, final_url=url, status_code=None, error="blocked_host", blocked_reason="ssrf_blocked")
    try:
        ips = _dns_lookup(host, timeout=5.0)
    except Exception as exc:
        return FetchResult(requested_url=url, final_url=url, status_code=None, error=f"dns:{exc.__class__.__name__}")
    if not ips or not all(is_public_ip(ip) for ip in ips):
        return FetchResult(requested_url=url, final_url=url, status_code=None, error="blocked_ip", blocked_reason="ssrf_blocked")
    try:
        with httpx.Client(timeout=httpx.Timeout(FETCH_SECONDS, connect=5.0), follow_redirects=True) as client:
            response = client.get(url, headers=BROWSER_HEADERS)
    except httpx.TimeoutException:
        return FetchResult(requested_url=url, final_url=url, status_code=None, error="timeout")
    except httpx.HTTPError as exc:
        return FetchResult(requested_url=url, final_url=url, status_code=None, error=str(exc)[:300])
    return FetchResult(
        requested_url=url,
        final_url=str(response.url),
        status_code=response.status_code,
        headers={key: value for key, value in response.headers.items()},
        content=response.content,
        content_type=response.headers.get("content-type", ""),
    )


async def _fetch_page(url: str) -> FetchResult:
    fetcher = get_fetcher("audit")
    if type(fetcher).__name__ == "MappingFetcher":
        return await asyncio.wait_for(fetcher.fetch(url, purpose="page"), timeout=FETCH_SECONDS)
    return await asyncio.wait_for(asyncio.to_thread(_blocking_fetch, url), timeout=FETCH_SECONDS + 2)


def _link_row(source: str, link: Any, **extra: Any) -> dict[str, Any] | None:
    target = normalize_url(_link_url(link) or (link.get("target_url") if isinstance(link, dict) else "") or "")
    if not source or not target:
        return None
    row = {
        "source_url": source,
        "target_url": target,
        "anchor_text": _link_field(link, "anchor_text") or _link_field(link, "text") or _link_field(link, "anchor"),
        "rel": _link_field(link, "rel"),
        "nofollow": bool(_link_field(link, "nofollow", False)),
        "is_internal": bool(_link_field(link, "is_internal", False)),
    }
    row.update({key: value for key, value in extra.items() if value is not None})
    return row


async def store_parsed_links(
    source_url: str,
    links: list[Any],
    *,
    only_domain: str | None = None,
    limit: int | None = None,
    discovery_source: str | None = None,
) -> int:
    store = get_store()
    source = normalize_url(source_url) or source_url
    cap = MAX_LINKS_PER_PAGE if limit is None else max(1, min(int(limit), 80))
    rows: list[dict[str, Any]] = []
    for link in links or []:
        row = _link_row(source, link, discovery_source=discovery_source)
        if not row:
            continue
        if only_domain and not _host_matches(row["target_url"], only_domain):
            continue
        rows.append(row)
        if len(rows) >= cap:
            break
    if not rows:
        return 0
    if hasattr(store, "upsert_links_bulk"):
        return await store.upsert_links_bulk(rows)
    stored = 0
    for row in rows:
        await store.upsert_link(row["source_url"], row["target_url"], **{key: value for key, value in row.items() if key not in {"source_url", "target_url"}})
        stored += 1
    return stored


async def harvest_stored_html(domain: str, *, limit_pages: int = 50) -> dict[str, Any]:
    """Rebuild links from already indexed HTML. No network."""
    tracked = normalize_domain(domain)
    store = get_store()
    pages = await store.list_pages()
    urls = await store.list_urls()
    urls_by_id = {str(row.get("id")): row for row in urls}
    harvested_pages = 0
    stored_links = 0
    skipped = 0
    for page in pages:
        if harvested_pages >= max(1, min(int(limit_pages or 50), 80)):
            break
        html = page.get("html") or ""
        url_row = urls_by_id.get(str(page.get("url_id") or ""))
        source = (
            page.get("final_url")
            or page.get("canonical_url")
            or (url_row or {}).get("normalized_url")
            or ""
        )
        source_key = normalize_url(source) or source
        if not html or not source_key:
            skipped += 1
            continue
        source_host = hostname_of(source_key) or ""
        on_domain = bool(tracked) and (source_host == tracked or source_host.endswith(f".{tracked}"))
        mentions = bool(tracked) and tracked in html.lower()
        if tracked and not on_domain and not mentions:
            skipped += 1
            continue
        parsed = parse_html(html, source_key)
        stored_links += await store_parsed_links(source_key, parsed.links)
        harvested_pages += 1
    return {
        "harvested_pages": harvested_pages,
        "stored_links": stored_links,
        "skipped_pages": skipped,
        "network": False,
    }


async def _index_url(url: str) -> dict[str, Any]:
    store = get_store()
    normalized = normalize_url(url) or url
    if not normalized:
        return {"url": url, "ok": False, "reason": "invalid_url", "stored_links": 0}
    host = hostname_of(normalized) or urlparse(normalized).hostname or ""
    domain_row = await store.upsert_domain(host) if host else None
    url_row = await store.upsert_url(
        normalized,
        hostname=host,
        scheme=urlparse(normalized).scheme,
        domain_id=(domain_row or {}).get("id"),
        crawl_status="in_progress",
        source_crawler="module_02_backlinks",
    )
    try:
        result = await _fetch_page(normalized)
    except asyncio.TimeoutError:
        await store.upsert_url(normalized, crawl_status="failed", last_error="timeout")
        return {"url": normalized, "ok": False, "reason": "timeout", "stored_links": 0}
    except Exception as exc:
        await store.upsert_url(normalized, crawl_status="failed", last_error=str(exc)[:500])
        return {"url": normalized, "ok": False, "reason": f"fetch_error:{exc.__class__.__name__}", "stored_links": 0}

    final_url = normalize_url(result.final_url or normalized) or normalized
    status_code = result.status_code
    content_type = (result.content_type or "").lower()
    body = result.content or b""
    is_html = "html" in content_type or "xhtml" in content_type or (not content_type and body[:64].lstrip().startswith(b"<"))
    if result.error or status_code is None or int(status_code) >= 400 or not body or not is_html:
        await store.upsert_url(
            final_url,
            crawl_status="failed",
            last_status_code=status_code,
            last_error=result.error or ("non_html" if body and not is_html else "http_error"),
        )
        return {
            "url": final_url,
            "ok": False,
            "reason": result.error or f"http_{status_code}",
            "stored_links": 0,
        }

    html = body.decode("utf-8", errors="ignore")
    if len(html) > 200_000:
        html = html[:200_000]
    parsed = parse_html(html, final_url)
    final_host = hostname_of(final_url) or host
    if final_host and final_host != host:
        domain_row = await store.upsert_domain(final_host)
        host = final_host
    url_row = await store.upsert_url(
        final_url,
        hostname=host,
        scheme=urlparse(final_url).scheme,
        domain_id=(domain_row or {}).get("id"),
        crawl_status="fetched_successfully",
        last_status_code=status_code,
        canonical_url=parsed.canonical_url,
        robots_meta=parsed.robots_meta,
        source_crawler="module_02_backlinks",
    )
    await store.upsert_page(
        str(url_row["id"]),
        http_status=status_code,
        title=parsed.title,
        meta_description=parsed.meta_description,
        h1=(parsed.headings.get("h1") or [None])[0],
        headings=parsed.headings,
        html=html,
        final_url=final_url,
        canonical_url=parsed.canonical_url,
        robots_meta=parsed.robots_meta,
        source_crawler="module_02_backlinks",
    )
    stored_links = await store_parsed_links(final_url, parsed.links)
    parsed_links = [
        {
            "url": normalize_url(_link_url(link)) or "",
            "anchor_text": _link_field(link, "anchor_text") or _link_field(link, "text"),
            "rel": _link_field(link, "rel"),
            "nofollow": bool(_link_field(link, "nofollow", False)),
            "is_internal": bool(_link_field(link, "is_internal", False)),
        }
        for link in parsed.links
        if normalize_url(_link_url(link))
    ]
    follow = [
        item["url"]
        for item in parsed_links
        if _host_matches(item["url"], host) and _crawlable(item["url"])
    ]
    return {
        "url": final_url,
        "ok": True,
        "status_code": status_code,
        "stored_links": stored_links,
        "links": parsed_links,
        "follow_urls": [item for item in follow if item and item != final_url],
    }


async def _seed_tavily_urls(seed: str, tracked: str, seen: set[str]) -> dict[str, Any]:
    """Ask Tavily for extra same-domain URLs, then fetch them with the local crawler."""
    from shared.tavily import compare_timing, tavily_crawl, tavily_enabled

    if not tavily_enabled():
        return {"used": False, "urls": [], "indexed": 0, "results": [], "compare": compare_timing(crawler_ms=None, tavily_ms=None)}
    payload = await tavily_crawl(seed)
    extras: list[str] = []
    for raw in payload.get("urls") or []:
        url = normalize_url(raw) or raw
        if not url or url in seen or not _host_matches(url, tracked) or not _crawlable(url):
            continue
        extras.append(url)
        if len(extras) >= MAX_PAGES:
            break
    extra_results: list[dict[str, Any]] = []
    indexed = 0
    stored_links = 0
    for url in extras:
        if url in seen:
            continue
        seen.add(url)
        result = await _index_url(url)
        extra_results.append(result)
        if result.get("ok"):
            indexed += 1
            stored_links += int(result.get("stored_links") or 0)
    return {
        "used": True,
        "status": payload.get("status"),
        "tavily_ms": payload.get("ms"),
        "tavily_urls": len(payload.get("urls") or []),
        "seeded_urls": extras,
        "indexed": indexed,
        "stored_links": stored_links,
        "results": extra_results,
        "message": payload.get("message"),
    }


async def crawl_domain_links(domain: str, *, start_url: str | None = None) -> dict[str, Any]:
    """Crawl the domain homepage plus a bounded set of same-domain links."""
    tracked = normalize_domain(domain or start_url or "")
    if not tracked:
        return {"started": False, "pages_indexed": 0, "message": "Enter a domain to crawl."}
    seed = resolve_start_url(domain, start_url) or f"https://{tracked}/"
    started_at = time.monotonic()
    queued = [seed]
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    indexed = 0
    stored_links = 0
    while queued and len(seen) < MAX_PAGES and (time.monotonic() - started_at) <= WAIT_SECONDS:
        current = queued.pop(0)
        key = normalize_url(current) or current
        if not key or key in seen:
            continue
        seen.add(key)
        result = await _index_url(key)
        results.append(result)
        if result.get("ok"):
            indexed += 1
            stored_links += int(result.get("stored_links") or 0)
            for follow in result.get("follow_urls") or []:
                if follow not in seen and follow not in queued and _host_matches(follow, tracked):
                    queued.append(follow)
    crawler_ms = round((time.monotonic() - started_at) * 1000, 1)
    tavily_info = await _seed_tavily_urls(seed, tracked, seen)
    if tavily_info.get("used"):
        results.extend(tavily_info.get("results") or [])
        indexed += int(tavily_info.get("indexed") or 0)
        stored_links += int(tavily_info.get("stored_links") or 0)
    from shared.tavily import compare_timing

    compare = compare_timing(crawler_ms=crawler_ms, tavily_ms=tavily_info.get("tavily_ms"))
    harvest = {"harvested_pages": 0, "stored_links": 0, "skipped_pages": 0, "network": False}
    failed = sum(1 for item in results if not item.get("ok"))
    if indexed <= 0:
        message = (
            f"Could not save pages from {tracked}. The crawler tried {len(results)} page(s). "
            "This website may be blocking the crawler, or the domain is not a public site."
        )
    else:
        message = (
            f"Saved {indexed} page(s) from {tracked} and stored {stored_links} link(s). "
            "This is the crawler's site graph, not Ahrefs DR/UR and not a web-wide backlink index."
        )
    if tavily_info.get("used") and tavily_info.get("tavily_ms") is not None:
        message = (
            f"{message} Tavily crawl {tavily_info.get('tavily_ms')} ms vs local crawler {crawler_ms} ms"
            + (f" ({compare.get('faster')} faster)." if compare.get("faster") else ".")
        )
    return {
        "started": True,
        "domain": tracked,
        "start_url": seed,
        "pages_attempted": len(results),
        "pages_indexed": indexed,
        "pages_failed": failed,
        "stored_links": stored_links,
        "harvest": harvest,
        "results": results,
        "message": message,
        "crawler": "module_02_bounded",
        "tavily": {
            **tavily_info,
            "compare": compare,
        },
        "performance": compare,
    }
