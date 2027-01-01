"""Module 01 customized crawler: find public URLs for a keyword and crawl them locally (bounded)."""
from __future__ import annotations

import asyncio
import base64
import os
import time
from typing import Any, Awaitable, Callable
from urllib.parse import parse_qsl, parse_qs, unquote, urlencode, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from modules.module_01_keyword_research.keywords_explorer.crawler_integration.adapter import (
    get_crawler_adapter,
    reset_crawler_adapter,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    parse_domain_input,
    url_matches_domain,
)
from shared.crawler.fetcher import HttpFetcher
from shared.crawler.parser import parse_html
from shared.crawler.runtime import get_fetcher
from shared.crawler.store import get_store
from shared.crawler.url_normalizer import hostname_of, normalize_url

UrlFinder = Callable[[str], Awaitable[list[str]]]

MAX_KEYWORD_URLS = 5
CRAWL_MAX_URLS = 12
CRAWL_WAIT_SECONDS = 180.0
SEARCH_TIMEOUT_SECONDS = 12.0
FETCH_TIMEOUT_SECONDS = 12.0
SEARCH_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
}

_url_finder: UrlFinder | None = None


def auto_crawl_enabled() -> bool:
    value = os.getenv("KEYWORD_DISCOVERY_AUTO_CRAWL", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def set_keyword_url_finder(finder: UrlFinder | None) -> None:
    global _url_finder
    _url_finder = finder


def _unwrap_search_url(href: str) -> str | None:
    raw = (href or "").strip()
    if not raw:
        return None
    if raw.startswith("//"):
        raw = "https:" + raw
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if "duckduckgo.com" in host and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        raw = unquote(target)
    elif host.endswith("bing.com") and parsed.path.startswith("/ck/"):
        encoded = parse_qs(parsed.query).get("u", [""])[0]
        if encoded.startswith("a1"):
            payload = encoded[2:]
            payload += "=" * (-len(payload) % 4)
            try:
                raw = base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8", "ignore")
            except Exception:
                return None
    normalized = normalize_url(raw)
    if not normalized:
        return None
    parsed = urlparse(normalized)
    kept = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True) if key.lower() != "msockid"]
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", urlencode(kept), ""))


def _collect_urls(candidates: list[str], *, limit: int) -> list[str]:
    urls: list[str] = []
    blocked_hosts = ("duckduckgo.com", "bing.com", "microsoft.com")
    for candidate in candidates:
        normalized = _unwrap_search_url(candidate)
        if not normalized or normalized in urls:
            continue
        host = (urlparse(normalized).hostname or "").lower()
        if any(host == item or host.endswith(f".{item}") for item in blocked_hosts):
            continue
        urls.append(normalized)
        if len(urls) >= limit:
            break
    return urls


async def _duckduckgo_html_urls(client: httpx.AsyncClient, query: str) -> list[str]:
    try:
        response = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
        if response.status_code >= 400 or not response.text:
            return []
    except Exception:
        return []
    soup = BeautifulSoup(response.text, "lxml")
    return [str(anchor.get("href") or "") for anchor in soup.select("a.result__a, a.result-link")]


async def _duckduckgo_api_urls(client: httpx.AsyncClient, query: str) -> list[str]:
    try:
        response = await client.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
        )
        payload = response.json()
    except Exception:
        return []
    urls: list[str] = []
    if payload.get("AbstractURL"):
        urls.append(str(payload["AbstractURL"]))
    for item in payload.get("Results") or []:
        if item.get("FirstURL"):
            urls.append(str(item["FirstURL"]))
    for item in payload.get("RelatedTopics") or []:
        if item.get("FirstURL"):
            urls.append(str(item["FirstURL"]))
        for nested in item.get("Topics") or []:
            if nested.get("FirstURL"):
                urls.append(str(nested["FirstURL"]))
    return urls


async def _bing_html_urls(client: httpx.AsyncClient, query: str) -> list[str]:
    try:
        response = await client.get("https://www.bing.com/search", params={"q": query})
        if response.status_code >= 400 or not response.text:
            return []
    except Exception:
        return []
    soup = BeautifulSoup(response.text, "lxml")
    hrefs = [str(anchor.get("href") or "") for anchor in soup.select("li.b_algo h2 a")]
    hrefs.extend(str(cite.get_text(" ", strip=True) or "") for cite in soup.select("li.b_algo cite"))
    return hrefs


async def find_keyword_urls(keyword: str, *, limit: int = MAX_KEYWORD_URLS) -> list[str]:
    """Return public result URLs for a keyword. Tests may replace this finder."""
    if _url_finder is not None:
        return list(await _url_finder(keyword))[:limit]
    query = (keyword or "").strip()
    if not query:
        return []
    from shared.tavily import tavily_enabled, tavily_search

    urls: list[str] = []
    if tavily_enabled():
        payload = await tavily_search(query, max_results=limit)
        urls = _collect_urls(list(payload.get("urls") or []), limit=limit)
        if len(urls) >= limit:
            return urls
    async with httpx.AsyncClient(timeout=SEARCH_TIMEOUT_SECONDS, follow_redirects=True, headers=SEARCH_HEADERS) as client:
        candidates = await _duckduckgo_html_urls(client, query)
        urls = _collect_urls(urls + candidates, limit=limit)
        if len(urls) < limit:
            urls = _collect_urls(urls + await _bing_html_urls(client, query), limit=limit)
        if len(urls) < limit:
            urls = _collect_urls(urls + await _duckduckgo_api_urls(client, query), limit=limit)
    return urls


async def _indexed_seed_urls(seeds: list[str]) -> list[str]:
    store = get_store()
    indexed: list[str] = []
    for seed in seeds:
        page = await store.get_page_by_url(seed)
        if page:
            indexed.append(seed)
    if indexed:
        return indexed
    seed_hosts = {urlparse(url).hostname for url in seeds}
    for row in await store.list_urls():
        url = str(row.get("normalized_url") or "")
        host = urlparse(url).hostname or str(row.get("hostname") or "")
        if host not in seed_hosts:
            continue
        page = await store.get_page_by_url(url)
        if page:
            indexed.append(url)
    return indexed


def _resolve_fetcher() -> tuple[HttpFetcher, bool]:
    """Use injected test fetcher when present; otherwise create a local Module 01 fetcher."""
    injected = None
    try:
        injected = get_fetcher("global")
    except Exception:
        injected = None
    if injected is not None and hasattr(injected, "fetch"):
        # Respect test/runtime injected fetcher (MappingFetcher/HttpFetcher).
        return injected, False
    return HttpFetcher(user_agent=SEARCH_HEADERS["User-Agent"], max_retries=1), True


def _global_crawler_running() -> bool:
    try:
        from features.global_crawler.crawler import get_global_crawler  # optional compatibility
        return bool(get_global_crawler().running)
    except Exception:
        return False


def _module01_render_enabled() -> bool:
    value = os.getenv("MODULE01_RENDER_FALLBACK", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def _render_with_playwright_sync(url: str, *, timeout_ms: int = 20000) -> dict[str, Any] | None:
    """Render a blocked/JS page with bundled Playwright Chromium (Module 01 local fallback)."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                context = browser.new_context(
                    user_agent=SEARCH_HEADERS["User-Agent"],
                    locale="en-US",
                    viewport={"width": 1440, "height": 900},
                )
                page = context.new_page()
                response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                status_code = response.status if response is not None else 200
                page.wait_for_timeout(600)
                html = page.content()
                final_url = normalize_url(page.url) or url
                title = (page.title() or "").strip()
                body_text = ""
                try:
                    body_text = (page.locator("body").inner_text(timeout=1500) or "").strip()
                except Exception:
                    body_text = ""
                blocked_markers = (
                    "access denied",
                    "attention required",
                    "checking your browser",
                    "just a moment",
                    "enable javascript and cookies",
                    "cloudflare",
                    "incapsula",
                    "akamai",
                    "pardon our interruption",
                    "you have been blocked",
                    "request unsuccessful",
                )
                lower = f"{title} {body_text[:1200]}".lower()
                if status_code >= 400 or len(body_text) < 80 or any(marker in lower for marker in blocked_markers):
                    return {
                        "error": f"render_blocked_or_empty(http_{status_code})",
                        "status_code": status_code,
                        "title": title[:160],
                    }
                return {
                    "status_code": status_code,
                    "content": html.encode("utf-8"),
                    "content_type": "text/html",
                    "final_url": final_url,
                    "method": "playwright_render",
                }
            finally:
                browser.close()
    except Exception as exc:
        return {"error": str(exc)[:500]}


async def _playwright_render_fallback(url: str) -> dict[str, Any] | None:
    if not _module01_render_enabled():
        return None
    return await asyncio.to_thread(_render_with_playwright_sync, url)


async def _crawl_single_url(fetcher: Any, url: str) -> dict[str, Any]:
    """Fetch + parse + store a single URL using shared store/parser/fetcher (Module 01 local crawl)."""
    store = get_store()
    normalized = normalize_url(url)
    if not normalized:
        return {"url": url, "ok": False, "reason": "invalid_url"}
    host = hostname_of(normalized) or urlparse(normalized).hostname or ""
    domain = await store.upsert_domain(host) if host else None
    await store.upsert_url(
        normalized,
        hostname=host,
        scheme=urlparse(normalized).scheme,
        domain_id=(domain or {}).get("id"),
        crawl_status="in_progress",
    )
    try:
        result = await fetcher.fetch(normalized, purpose="page")
    except Exception as exc:
        await store.upsert_url(normalized, crawl_status="failed", last_error=str(exc)[:500])
        return {"url": normalized, "ok": False, "reason": f"fetch_error:{exc.__class__.__name__}"}

    final_url = normalize_url(result.final_url or normalized) or normalized
    final_host = hostname_of(final_url) or host
    if final_host and final_host != host:
        domain = await store.upsert_domain(final_host)
        host = final_host
    content_type = (getattr(result, "content_type", "") or "").lower()
    body = getattr(result, "content", b"") or getattr(result, "body", b"") or b""
    status_code = getattr(result, "status_code", None)
    is_html = "html" in content_type or "xhtml" in content_type
    if status_code is None or status_code >= 400 or not body or not is_html:
        render_used = False
        fallback = await _playwright_render_fallback(normalized)
        if fallback and not fallback.get("error") and fallback.get("content"):
            status_code = int(fallback.get("status_code") or 0) or 200
            body = fallback["content"]
            content_type = str(fallback.get("content_type") or "text/html")
            final_url = str(fallback.get("final_url") or final_url)
            final_host = hostname_of(final_url) or host
            if final_host and final_host != host:
                domain = await store.upsert_domain(final_host)
                host = final_host
            is_html = True
            render_used = True
            result = type(result)(
                requested_url=normalized,
                final_url=final_url,
                status_code=status_code,
                headers={"content-type": content_type},
                content=body,
                content_type=content_type,
            )
        else:
            await store.upsert_url(
                final_url,
                hostname=host,
                domain_id=(domain or {}).get("id"),
                crawl_status="failed",
                last_status_code=status_code,
                last_error=getattr(result, "error", None) or ("non_html" if body and not is_html else "http_error"),
            )
            reason = getattr(result, "error", None) or f"http_{status_code}"
            if fallback and fallback.get("error"):
                reason = f"{reason}; render_fallback:{fallback['error'][:160]}"
            return {"url": final_url, "ok": False, "reason": reason}

    html = body.decode("utf-8", errors="ignore")
    render_used = locals().get("render_used", False)
    parsed = parse_html(html, final_url)
    url_row = await store.upsert_url(
        final_url,
        hostname=host,
        scheme=urlparse(final_url).scheme,
        domain_id=(domain or {}).get("id"),
        crawl_status="fetched_successfully",
        last_status_code=status_code,
        canonical_url=parsed.canonical_url,
        robots_meta=parsed.robots_meta,
    )
    page = await store.upsert_page(
        str(url_row["id"]),
        http_status=status_code,
        title=parsed.title,
        meta_description=parsed.meta_description,
        h1=(parsed.headings.get("h1") or [None])[0],
        headings=parsed.headings,
        word_count=len((parsed.title or "").split()) + len((parsed.meta_description or "").split()),
        html=html,
        final_url=final_url,
        canonical_url=parsed.canonical_url,
        robots_meta=parsed.robots_meta,
    )
    stored_links = await store_parsed_links(final_url, parsed.links)
    return {
        "url": final_url,
        "ok": True,
        "page_id": str((page or {}).get("id") or ""),
        "status_code": status_code,
        "method": "playwright_render" if render_used else "http",
        "stored_links": stored_links,
    }


async def store_parsed_links(source_url: str, links: list[Any]) -> int:
    """Persist outbound links discovered on a crawled page."""
    store = get_store()
    stored = 0
    source = normalize_url(source_url) or source_url
    for link in links or []:
        target = normalize_url(getattr(link, "url", None) or (link.get("url") if isinstance(link, dict) else None))
        if not source or not target:
            continue
        await store.upsert_link(
            source,
            target,
            anchor_text=getattr(link, "anchor_text", None) if not isinstance(link, dict) else link.get("anchor_text"),
            rel=getattr(link, "rel", None) if not isinstance(link, dict) else link.get("rel"),
            nofollow=bool(getattr(link, "nofollow", False) if not isinstance(link, dict) else link.get("nofollow")),
            is_internal=bool(getattr(link, "is_internal", False) if not isinstance(link, dict) else link.get("is_internal")),
        )
        stored += 1
    return stored


def _prioritize_page_links(links: list[Any], domain: str | None) -> list[Any]:
    if not domain:
        return list(links or [])[:80]
    preferred: list[Any] = []
    rest: list[Any] = []
    needle = domain.lower().removeprefix("www.")
    for link in links or []:
        target = str(getattr(link, "url", None) or (link.get("url") if isinstance(link, dict) else "") or "")
        if needle and needle in target.lower():
            preferred.append(link)
        else:
            rest.append(link)
    return (preferred + rest)[:80]


async def harvest_links_from_stored_pages(*, domain: str | None = None) -> dict[str, Any]:
    """Rebuild link signals from stored HTML. When a domain is given, only related pages are parsed."""
    store = get_store()
    pages, urls, existing_links = await asyncio.gather(store.list_pages(), store.list_urls(), store.list_links())
    urls_by_id = {str(row.get("id")): row for row in urls}
    sources_with_links = {
        normalize_url(str(link.get("source_url") or "")) or str(link.get("source_url") or "")
        for link in existing_links
    }
    domain_needle = (domain or "").lower().removeprefix("www.")
    harvested_pages = 0
    stored_links = 0
    skipped_pages = 0
    for page in pages:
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
            continue
        source_host = hostname_of(source_key) or ""
        on_domain = bool(domain_needle) and (
            source_host == domain_needle or source_host.endswith(f".{domain_needle}") or source_host == f"www.{domain_needle}"
        )
        mentions_domain = bool(domain_needle) and domain_needle in html.lower()
        if domain and not on_domain and not mentions_domain:
            skipped_pages += 1
            continue
        if on_domain and source_key in sources_with_links:
            skipped_pages += 1
            continue
        if not domain and source_key in sources_with_links:
            skipped_pages += 1
            continue
        parsed = parse_html(html, source_key)
        stored_links += await store_parsed_links(source_key, _prioritize_page_links(parsed.links, domain))
        harvested_pages += 1
        sources_with_links.add(source_key)
    reset_crawler_adapter()
    return {
        "harvested_pages": harvested_pages,
        "stored_links": stored_links,
        "skipped_pages": skipped_pages,
        "message": f"Stored {stored_links} link(s) from {harvested_pages} indexed page(s).",
    }


async def crawl_seed_urls(urls: list[str], *, wait_seconds: float = CRAWL_WAIT_SECONDS) -> dict[str, Any]:
    """Crawl URLs locally in Module 01 (bounded) and store indexed pages."""
    seeds = [url for url in (normalize_url(item) for item in urls) if url][:CRAWL_MAX_URLS]
    if not seeds:
        return {"started": False, "seeds": [], "indexed_urls": [], "message": "No crawlable URLs were found."}

    started_at = time.monotonic()
    queued_while_running = _global_crawler_running()
    fetcher, owns_fetcher = _resolve_fetcher()
    results: list[dict[str, Any]] = []
    try:
        for seed in seeds:
            if (time.monotonic() - started_at) > wait_seconds:
                break
            results.append(await _crawl_single_url(fetcher, seed))
    finally:
        if owns_fetcher:
            try:
                await fetcher.aclose()
            except Exception:
                pass

    indexed = await _indexed_seed_urls(seeds)
    reset_crawler_adapter()
    failed = sum(1 for item in results if not item.get("ok"))
    host = hostname_of(seeds[0]) or ""
    message = plain_crawl_message(
        hostname=host,
        saved_pages=len(indexed),
        attempted=len(seeds),
        failed=failed,
    )
    return {
        "started": True,
        "seeds": seeds,
        "indexed_urls": indexed,
        "results": results,
        "queued_while_running": queued_while_running,
        "message": message,
        "crawler": "module_01_local",
    }


_SKIP_CRAWL_SUFFIXES = (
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


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def plain_site_name(hostname: str | None) -> str:
    host = str(hostname or "").strip().lower()
    return host[4:] if host.startswith("www.") else host


def plain_crawl_message(
    *,
    hostname: str,
    saved_pages: int,
    attempted: int,
    failed: int = 0,
) -> str:
    site = plain_site_name(hostname) or "this website"
    if saved_pages <= 0:
        tried = f" The crawler tried {_plural(attempted, 'page')}." if attempted else ""
        failed_note = f" {_plural(failed, 'page')} could not be saved." if failed else ""
        return (
            f"Could not save any pages from {site}.{tried}{failed_note} "
            "This website may be blocking the crawler. Paste 1 to 5 public page URLs from this site and try again."
        )
    parts = [
        f"Saved {_plural(saved_pages, 'page')} from {site}.",
        f"The crawler tried {_plural(attempted, 'page')}.",
    ]
    if failed:
        parts.append(f"{_plural(failed, 'page')} could not be saved.")
    if saved_pages < 2:
        parts.append(
            "The cannibalization report needs at least 2 saved pages, so it cannot compare this website yet."
        )
    else:
        parts.append("Click Check saved pages to look for competing URLs.")
    return " ".join(parts)


def _path_matches(url: str, path: str) -> bool:
    if not path:
        return True
    page_path = urlparse(url).path or "/"
    wanted = path.rstrip("/") or path
    return page_path == wanted or page_path.startswith(f"{wanted}/") or page_path.rstrip("/") == wanted


def _crawlable_page_url(url: str) -> bool:
    path = (urlparse(url).path or "/").lower()
    return not any(path.endswith(suffix) for suffix in _SKIP_CRAWL_SUFFIXES)


async def _discover_domain_follow_urls(
    domain: str,
    *,
    path: str = "",
    already: set[str] | None = None,
    limit: int = CRAWL_MAX_URLS,
) -> list[str]:
    reset_crawler_adapter()
    adapter = get_crawler_adapter()
    indexed = {
        normalize_url(str(page.get("url") or "")) or str(page.get("url") or "")
        for page in await adapter.pages_for_domain(domain)
    }
    seen = set(already or set()) | {item for item in indexed if item}
    preferred: list[str] = []
    fallback: list[str] = []
    for link in await adapter.list_links():
        target = normalize_url(str(link.get("target_url") or ""))
        if not target or target in seen or not _crawlable_page_url(target):
            continue
        if not url_matches_domain(target, domain):
            continue
        seen.add(target)
        if _path_matches(target, path):
            preferred.append(target)
        else:
            fallback.append(target)
        if len(preferred) >= limit:
            break
    chosen = preferred[:limit]
    if len(chosen) < limit:
        chosen.extend(fallback[: limit - len(chosen)])
    return chosen


async def crawl_domain_pages(
    domain: str,
    urls: list[str] | None = None,
    *,
    path: str = "",
    start_url: str | None = None,
    wait_seconds: float = CRAWL_WAIT_SECONDS,
) -> dict[str, Any]:
    """Crawl seed URLs, then follow a bounded set of same-domain links."""
    parsed = parse_domain_input(domain)
    hostname = str((parsed or {}).get("hostname") or domain)
    seeds = [url for url in (urls or []) if url]
    if not seeds:
        seeds = [start_url or str((parsed or {}).get("start_url") or f"https://{hostname}")]
    crawler_started = time.monotonic()
    first = await crawl_seed_urls(seeds, wait_seconds=wait_seconds)
    crawler_ms = round((time.monotonic() - crawler_started) * 1000, 1)
    indexed = list(first.get("indexed_urls") or [])
    remaining = max(0, CRAWL_MAX_URLS - len(first.get("seeds") or seeds))
    tavily_info = None
    from shared.tavily import compare_timing, tavily_crawl, tavily_enabled

    if tavily_enabled() and seeds:
        tavily_info = await tavily_crawl(str(seeds[0]))
        extra = [
            url
            for url in (tavily_info.get("urls") or [])
            if url and url not in indexed and url_matches_domain(url, hostname)
        ]
        tavily_info = {**tavily_info, "seeded_urls": extra[:remaining]}
    follow = await _discover_domain_follow_urls(
        hostname,
        path=path or str((parsed or {}).get("path") or ""),
        already=set(first.get("seeds") or []),
        limit=remaining,
    )
    second: dict[str, Any] = {"started": False, "seeds": [], "indexed_urls": [], "results": []}
    extra_seeds = list((tavily_info or {}).get("seeded_urls") or [])
    follow = extra_seeds + [url for url in follow if url not in extra_seeds]
    follow = follow[:remaining]
    if follow:
        second = await crawl_seed_urls(follow, wait_seconds=wait_seconds)
        indexed.extend(url for url in (second.get("indexed_urls") or []) if url not in indexed)
    reset_crawler_adapter()
    pages = await get_crawler_adapter().pages_for_domain(hostname)
    page_urls = [
        normalize_url(str(page.get("url") or "")) or str(page.get("url") or "")
        for page in pages
        if page.get("url")
    ]
    attempted = len(first.get("seeds") or seeds) + len(second.get("seeds") or [])
    results = list(first.get("results") or []) + list(second.get("results") or [])
    failed = sum(1 for item in results if not item.get("ok"))
    saved_pages = len(page_urls)
    message = plain_crawl_message(
        hostname=hostname,
        saved_pages=saved_pages,
        attempted=attempted,
        failed=failed,
    )
    compare = compare_timing(crawler_ms=crawler_ms, tavily_ms=(tavily_info or {}).get("ms"))
    if tavily_info and tavily_info.get("ms") is not None:
        message = (
            f"{message} Tavily crawl {tavily_info.get('ms')} ms vs local crawler {crawler_ms} ms"
            + (f" ({compare.get('faster')} faster)." if compare.get("faster") else ".")
        )
    return {
        "started": True,
        "domain": hostname,
        "seeds": list(first.get("seeds") or []) + list(second.get("seeds") or []),
        "followed_urls": follow,
        "indexed_urls": page_urls or indexed,
        "pages_indexed": saved_pages,
        "pages_attempted": attempted,
        "pages_failed": failed,
        "results": results,
        "message": message,
        "crawler": "module_01_local",
        "tavily": tavily_info,
        "performance": compare,
    }


async def crawl_for_keyword(keyword: str, *, domain_url: str | None = None) -> dict[str, Any]:
    """Find URLs for a missing keyword or domain and crawl them with Module 01 crawler."""
    if domain_url:
        result = await crawl_domain_pages(keyword, urls=[domain_url], start_url=domain_url)
        result["keyword"] = keyword
        result["source"] = "domain"
        return result
    urls = await find_keyword_urls(keyword)
    result = await crawl_seed_urls([url for url in urls if url])
    result["keyword"] = keyword
    result["source"] = "keyword_search"
    return result
