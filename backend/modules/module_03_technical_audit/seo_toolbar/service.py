"""AH-M10 SEO Toolbar service."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.shared.page_text import html_to_text
from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.seo_toolbar.inspect import (
    check_authority,
    check_backlinks,
    check_broken_links,
    check_keyword,
    crawl_time_difference,
    host_of,
    norm_url,
    toolbar_snapshot,
)
from shared.crawler.store import get_store, memory_store_enabled
from shared.database.connection import connection_sync

CHECKERS = {"keyword", "serp", "backlink", "broken-link", "authority"}


class SeoToolbarService:
    async def _load_index(self) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, int], set[str], list[dict[str, Any]]]:
        store = get_store()
        raw_pages = await store.list_pages()
        urls = {str(row.get("id")): row for row in await store.list_urls()}
        links = await store.list_links()
        pages: dict[str, dict[str, Any]] = {}
        page_statuses: dict[str, int] = {}
        error_urls: set[str] = set()
        for page in raw_pages:
            url_row = urls.get(str(page.get("url_id") or "")) or {}
            final_url = norm_url(url_row.get("normalized_url") or page.get("final_url") or "")
            if not final_url:
                continue
            pages[final_url] = {
                "url": final_url,
                "http_status": page.get("http_status"),
                "title": page.get("title") or "",
                "meta_description": page.get("meta_description") or "",
                "canonical_url": page.get("canonical_url") or "",
                "headings": page.get("headings") or {},
                "body_text": html_to_text(page.get("html")),
                "last_crawled_at": page.get("last_crawled_at"),
            }
            if page.get("http_status") is not None:
                page_statuses[final_url] = int(page.get("http_status"))
            if url_row.get("crawl_status") == "failed":
                error_urls.add(final_url)
        return raw_pages, pages, page_statuses, error_urls, links

    def _find_page(self, pages: dict[str, dict[str, Any]], url: str) -> dict[str, Any] | None:
        target = norm_url(url)
        if target in pages:
            return pages[target]
        target_host = host_of(target)
        for key, page in pages.items():
            if host_of(key) == target_host:
                return page
        return None

    async def inspect(self, url: str) -> dict[str, Any]:
        if not norm_url(url):
            raise Module03Error("A URL is required")
        _raw, pages, _statuses, _errors, links = await self._load_index()
        page = self._find_page(pages, url)
        snapshot = toolbar_snapshot(url, page, links, (page or {}).get("body_text") or "")
        snapshot["disclaimer"] = (
            "Toolbar data comes from the crawler index. Compare with the site audit to spot "
            "differences, especially in crawl time."
        )
        return snapshot

    async def check(self, checker: str, payload: dict[str, Any]) -> dict[str, Any]:
        if checker not in CHECKERS:
            raise Module03Error(f"checker must be one of: {', '.join(sorted(CHECKERS))}")
        _raw, pages, page_statuses, error_urls, links = await self._load_index()
        if checker == "keyword":
            url = str(payload.get("url") or "")
            keyword = str(payload.get("keyword") or "").strip()
            if not url or not keyword:
                raise Module03Error("keyword check needs url and keyword")
            page = self._find_page(pages, url)
            result = check_keyword(page, (page or {}).get("body_text") or "", keyword)
        elif checker == "serp":
            result = await self._check_serp(payload)
        elif checker == "backlink":
            target = str(payload.get("url") or payload.get("domain") or "").strip()
            if not target:
                raise Module03Error("backlink check needs a url or domain")
            result = check_backlinks(target, links)
        elif checker == "broken-link":
            url = str(payload.get("url") or "").strip()
            if not url:
                raise Module03Error("broken-link check needs a url")
            result = check_broken_links(url, links, error_urls, page_statuses)
        else:
            domain = str(payload.get("domain") or "").strip()
            if not domain:
                raise Module03Error("authority check needs a domain")
            result = check_authority(domain, links)
        result["checker"] = checker
        result["disclaimer"] = "Quick checks read the crawler index and stored rankings. Missing data stays unavailable."
        return result

    async def _check_serp(self, payload: dict[str, Any]) -> dict[str, Any]:
        keyword = str(payload.get("keyword") or "").strip().lower()
        domain = host_of(str(payload.get("domain") or ""))
        if not keyword or not domain:
            raise Module03Error("serp check needs keyword and domain")
        rows = self._latest_rankings(keyword, domain)
        if rows is None:
            return {"status": "unavailable", "reason": "ranking_source_not_configured", "keyword": keyword, "domain": domain}
        if not rows:
            return {"status": "ok", "keyword": keyword, "domain": domain, "position": None, "position_status": "not_tracked"}
        row = rows[0]
        return {
            "status": "ok",
            "keyword": keyword,
            "domain": domain,
            "position": row.get("position"),
            "position_status": row.get("position_status") or "ranked",
            "url": row.get("ranking_url"),
            "checked_at": row.get("checked_at"),
        }

    def _latest_rankings(self, keyword: str, domain: str) -> list[dict[str, Any]] | None:
        if memory_store_enabled():
            store = get_store()
            matches = [
                row
                for row in getattr(store, "rankings", [])
                if str(row.get("keyword") or "").lower() == keyword and host_of(row.get("domain")) == domain
            ]
            matches.sort(key=lambda row: str(row.get("checked_at") or ""), reverse=True)
            return matches[:1]
        try:
            with connection_sync() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT r.position, r.position_status, r.ranking_url, r.checked_at
                        FROM kr_rankings r
                        JOIN kr_tracked_keywords k ON k.id = r.tracked_keyword_id
                        WHERE lower(k.keyword) = %s AND lower(r.domain) = %s
                        ORDER BY r.checked_at DESC
                        LIMIT 1
                        """,
                        (keyword, domain),
                    )
                    rows = cur.fetchall()
                conn.commit()
            return rows
        except Exception:
            return None

    async def compare(self, user_id: str | None, url: str) -> dict[str, Any]:
        """Compare the toolbar result for a URL with the same URL in the latest site audit."""
        if not norm_url(url):
            raise Module03Error("A URL is required")
        toolbar = await self.inspect(url)
        audit = self._latest_audit_result(user_id, norm_url(url))
        if toolbar.get("status") != "ok":
            return {"toolbar": toolbar, "audit": None, "comparison": None, "status": "toolbar_url_not_in_index"}
        if not audit:
            return {
                "toolbar": toolbar,
                "audit": None,
                "comparison": {
                    "audit_found": False,
                    "crawl_time": None,
                    "field_differences": [],
                    "summary": "No audit result for this URL yet. Run a site audit crawl to compare.",
                },
            }
        audit_url = norm_url(audit.get("normalized_url") or audit.get("url"))
        toolbar_time = toolbar.get("crawled_at")
        audit_time = audit.get("created_at") or audit.get("finished_at")
        time_check = crawl_time_difference(toolbar_time, audit_time)
        field_differences = []
        pairs = (
            ("title", toolbar.get("title") or "", audit.get("title") or ""),
            ("meta_description", toolbar.get("meta_description") or "", audit.get("meta_description") or ""),
            ("canonical_url", toolbar.get("canonical_url") or "", audit.get("canonical_url") or ""),
            ("http_status", str(toolbar.get("http_status") or ""), str(audit.get("http_status") or "")),
        )
        for name, left, right in pairs:
            if left != right:
                field_differences.append({"field": name, "toolbar": left, "audit": right})
        return {
            "status": "ok",
            "toolbar": toolbar,
            "audit": {
                "url": audit_url,
                "http_status": audit.get("http_status"),
                "title": audit.get("title"),
                "meta_description": audit.get("meta_description"),
                "canonical_url": audit.get("canonical_url"),
                "crawled_at": audit_time,
                "crawl_status": audit.get("crawl_status"),
            },
            "comparison": {
                "audit_found": True,
                "crawl_time": {
                    "toolbar_crawled_at": toolbar_time,
                    "audit_crawled_at": audit_time,
                    **time_check,
                },
                "field_differences": field_differences,
                "summary": (
                    time_check.get("reason")
                    if time_check.get("comparable")
                    else "Crawl timestamps are missing; cannot compare freshness."
                ),
            },
            "disclaimer": (
                "The toolbar reads the crawler index; the audit reads the latest site-audit crawl. "
                "Differences in crawl time mean the two snapshots were taken at different moments."
            ),
        }

    def _latest_audit_result(self, user_id: str | None, url: str) -> dict[str, Any] | None:
        if memory_store_enabled():
            store = get_store()
            matches = [
                row
                for row in getattr(store, "audit_results", [])
                if norm_url(row.get("normalized_url") or row.get("url")) == url
            ]
            matches.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
            return matches[0] if matches else None
        try:
            with connection_sync() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ar.*, pc.status AS crawl_status, pc.finished_at
                        FROM audit_results ar
                        JOIN project_crawls pc ON pc.id = ar.project_crawl_id
                        JOIN projects p ON p.id = ar.project_id
                        WHERE p.owner_id = %s AND ar.normalized_url = %s
                        ORDER BY ar.created_at DESC
                        LIMIT 1
                        """,
                        (user_id, url),
                    )
                    row = cur.fetchone()
                conn.commit()
            return row
        except Exception:
            return None


_service: SeoToolbarService | None = None


def get_toolbar_service() -> SeoToolbarService:
    global _service
    if _service is None:
        _service = SeoToolbarService()
    return _service


def reset_toolbar_service() -> None:
    global _service
    _service = None
