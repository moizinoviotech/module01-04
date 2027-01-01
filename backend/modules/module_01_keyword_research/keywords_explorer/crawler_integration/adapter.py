"""Read-only access to shared crawler store data."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.crawler_integration.data_processor import (
    enrich_page,
    page_search_blob,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    distinctive_seed_tokens,
    domain_matches,
    expand_seed_tokens,
    normalize_keyword,
    phrase_matches,
    root_domain,
    token_matches_vocabulary,
    tokenize,
)
from urllib.parse import urlparse
from shared.crawler.store import get_store

_CACHE_TTL_SECONDS = 180.0


def _memory_revision(store: Any) -> tuple[int, int, int, int] | None:
    pages = getattr(store, "pages", None)
    if not isinstance(pages, dict):
        return None
    return (
        len(pages),
        len(getattr(store, "urls", {}) or {}),
        len(getattr(store, "domains", {}) or {}),
        len(getattr(store, "links", {}) or {}),
    )


def _prepare_page(page: dict[str, Any]) -> dict[str, Any]:
    """Attach reusable search and difficulty fields to an enriched page."""
    headings = page.get("headings") or {}
    heading_text = " ".join(item for values in headings.values() for item in values)
    blob = page_search_blob(page)
    page["search_blob"] = blob
    page["search_blob_tokens"] = set(tokenize(blob))
    page["_norm_title"] = normalize_keyword(page.get("title"))
    page["_norm_h1"] = normalize_keyword(" ".join(headings.get("h1") or []))
    page["_norm_headings"] = normalize_keyword(heading_text)
    page["_norm_meta"] = normalize_keyword(page.get("meta_description"))
    page["_norm_body"] = normalize_keyword(page.get("body_text"))
    page["_page_text"] = " ".join(
        [
            page.get("title") or "",
            page.get("meta_description") or "",
            page.get("body_text") or "",
        ]
    )
    return page


class CrawlerAdapter:
    """Reuse existing crawl-store interfaces without writing crawler records."""

    def __init__(self) -> None:
        self._store_id: int | None = None
        self._revision: tuple[int, int, int, int] | None = None
        self._pages: list[dict[str, Any]] | None = None
        self._links: list[dict[str, Any]] | None = None
        self._pages_loaded_at = 0.0
        self._links_loaded_at = 0.0
        self._lock = asyncio.Lock()

    def _cache_valid(self, store: Any, store_id: int, loaded_at: float) -> bool:
        if self._store_id != store_id:
            return False
        revision = _memory_revision(store)
        if revision is not None:
            return revision == self._revision
        return (time.monotonic() - loaded_at) < _CACHE_TTL_SECONDS

    async def load_pages(self) -> list[dict[str, Any]]:
        """Return enriched crawler pages joined to URLs and domains."""
        store = get_store()
        store_id = id(store)
        if self._pages is not None and self._cache_valid(store, store_id, self._pages_loaded_at):
            return self._pages
        async with self._lock:
            store = get_store()
            store_id = id(store)
            if self._pages is not None and self._cache_valid(store, store_id, self._pages_loaded_at):
                return self._pages
            urls_list, domains, raw_pages = await self._read_store_snapshot(store)
            urls = {str(row.get("id")): row for row in urls_list}
            domains_by_id = {str(row.get("id")): row for row in domains}
            domains_by_host = {
                str(row.get("hostname") or "").lower(): row for row in domains
            }
            pages: list[dict[str, Any]] = []
            for page in raw_pages:
                url_row = urls.get(str(page.get("url_id") or ""))
                domain_row = None
                if url_row and url_row.get("domain_id"):
                    domain_row = domains_by_id.get(str(url_row.get("domain_id")))
                if domain_row is None and url_row:
                    domain_row = domains_by_host.get(str(url_row.get("hostname") or "").lower())
                pages.append(_prepare_page(enrich_page(page, url_row, domain_row)))
            self._store_id = store_id
            self._revision = _memory_revision(store)
            self._pages = pages
            self._pages_loaded_at = time.monotonic()
            return pages

    async def _read_store_snapshot(self, store: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return await asyncio.gather(
                    store.list_urls(),
                    store.list_domains(),
                    store.list_pages(),
                )
            except Exception as exc:
                last_error = exc
                message = str(exc).lower()
                if "max clients" not in message and "connection" not in message:
                    raise
                await asyncio.sleep(0.7 * (attempt + 1))
        assert last_error is not None
        raise last_error

    def _page_matches_domain(
        self,
        page: dict[str, Any],
        domain: str,
        *,
        include_subdomains: bool = False,
        path: str = "",
    ) -> bool:
        host_ok = domain_matches(page.get("hostname"), domain, include_subdomains=include_subdomains) or domain_matches(
            _host_from_url(page.get("url")),
            domain,
            include_subdomains=include_subdomains,
        )
        if not host_ok:
            return False
        if not path:
            return True
        page_path = urlparse(str(page.get("url") or "")).path or "/"
        return page_path == path or page_path.startswith(f"{path}/") or page_path.rstrip("/") == path

    async def pages_for_domain(
        self,
        domain: str,
        *,
        include_subdomains: bool = False,
        path: str = "",
    ) -> list[dict[str, Any]]:
        """Return indexed pages whose hostname matches the requested domain."""
        return [
            page
            for page in await self.load_pages()
            if self._page_matches_domain(
                page,
                domain,
                include_subdomains=include_subdomains,
                path=path,
            )
        ]

    async def inspect_domain(
        self,
        domain: str,
        *,
        include_subdomains: bool = False,
        path: str = "",
    ) -> dict[str, Any]:
        """Explain whether the crawler has domain, URL, or page records."""
        store = get_store()
        domains, urls, pages = await asyncio.gather(
            store.list_domains(),
            store.list_urls(),
            self.load_pages(),
        )
        matching_domains = [
            row
            for row in domains
            if domain_matches(row.get("hostname"), domain, include_subdomains=include_subdomains)
        ]
        matching_urls = [
            row
            for row in urls
            if domain_matches(row.get("hostname"), domain, include_subdomains=include_subdomains)
            or domain_matches(_host_from_url(row.get("normalized_url")), domain, include_subdomains=include_subdomains)
        ]
        matching_pages = [
            page
            for page in pages
            if self._page_matches_domain(page, domain, include_subdomains=include_subdomains, path="")
        ]
        path_pages = [
            page
            for page in matching_pages
            if self._page_matches_domain(page, domain, include_subdomains=include_subdomains, path=path)
        ]
        status_counts: dict[str, int] = {}
        for row in matching_urls:
            status = str(row.get("crawl_status") or "unknown")
            status_counts[status] = status_counts.get(status, 0) + 1
        successful_urls = sum(
            1
            for row in matching_urls
            if str(row.get("crawl_status") or "") in {"fetched_successfully", "fetched", "completed"}
        )
        return {
            "requested_domain": domain,
            "root_domain": root_domain(domain),
            "domain_in_crawler": bool(matching_domains or matching_urls),
            "domain_records": len(matching_domains),
            "url_count": len(matching_urls),
            "successful_url_count": successful_urls,
            "page_count": len(matching_pages),
            "path_page_count": len(path_pages) if path else len(matching_pages),
            "crawl_status_counts": status_counts,
            "hosts": sorted({str(row.get("hostname") or "") for row in matching_urls if row.get("hostname")}),
        }

    async def pages_matching_seed(self, seed: str) -> list[dict[str, Any]]:
        """Return indexed pages whose content contains the seed terms as whole tokens."""
        pages = await self.load_pages()
        vocabulary: set[str] = set()
        page_tokens: list[tuple[dict[str, Any], set[str], str]] = []
        for page in pages:
            blob = page.get("search_blob") or page_search_blob(page)
            blob_tokens = set(page.get("search_blob_tokens") or tokenize(blob))
            vocabulary.update(blob_tokens)
            page_tokens.append((page, blob_tokens, blob))
        tokens = expand_seed_tokens(seed, vocabulary)
        if not tokens:
            return []
        needed = distinctive_seed_tokens(seed, vocabulary) or tokens
        matched: list[dict[str, Any]] = []
        for page, blob_tokens, blob in page_tokens:
            if phrase_matches(seed, blob) or phrase_matches(normalize_keyword(seed), blob) or (
                needed and all(token_matches_vocabulary(token, blob_tokens) for token in needed)
            ):
                matched.append(page)
        return matched

    async def list_links(self) -> list[dict[str, Any]]:
        """Return crawler link records used as optional backlink signals."""
        store = get_store()
        store_id = id(store)
        if self._links is not None and self._cache_valid(store, store_id, self._links_loaded_at):
            return self._links
        links = await store.list_links()
        self._store_id = store_id
        self._revision = _memory_revision(store)
        self._links = links
        self._links_loaded_at = time.monotonic()
        return links

    async def crawler_snapshot_ids(self) -> dict[str, int]:
        """Return counts of crawler-owned records without mutating them."""
        store = get_store()
        pages, urls, domains, links = await asyncio.gather(
            store.list_pages(),
            store.list_urls(),
            store.list_domains(),
            store.list_links(),
        )
        return {
            "pages": len(pages),
            "urls": len(urls),
            "domains": len(domains),
            "links": len(links),
        }


def _host_from_url(url: str | None) -> str | None:
    if not url:
        return None
    from shared.crawler.url_normalizer import hostname_of

    return hostname_of(url)


_adapter: CrawlerAdapter | None = None


def get_crawler_adapter() -> CrawlerAdapter:
    """Return the process-wide crawler adapter."""
    global _adapter
    if _adapter is None:
        _adapter = CrawlerAdapter()
    return _adapter


def reset_crawler_adapter() -> CrawlerAdapter:
    """Drop cached crawler pages so the next read hits the store."""
    global _adapter
    _adapter = CrawlerAdapter()
    return _adapter
