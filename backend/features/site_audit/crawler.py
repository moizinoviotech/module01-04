"""Project Site Audit crawler. Uses the shared engine with a site-scoped policy."""
from __future__ import annotations

import asyncio
from typing import Any

from config import settings
from features.site_audit.audit_results import apply_crawl_wide_issues, save_audit_result
from shared.crawler.crawl_manager import SharedCrawlEngine
from shared.crawler.models import CrawlPolicy, utcnow
from shared.crawler.runtime import get_fetcher
from shared.crawler.statuses import is_successful_crawl
from shared.crawler.store import get_store
from shared.crawler.url_discovery import discover_sitemap_page_urls
from shared.crawler.url_normalizer import hostname_of, is_same_host, normalize_url

SOURCE = "SEOPlatformSiteAudit"


class SiteAuditCrawler:
    """Crawl one project website and store audit-specific results."""

    def __init__(self) -> None:
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.cancel_flags: dict[str, asyncio.Event] = {}

    def policy(
        self,
        *,
        host: str,
        max_urls: int,
        concurrency: int,
        urls_per_minute: float,
        max_depth: int | None = None,
        include_subdomains: bool = False,
        render_js: bool = False,
    ) -> CrawlPolicy:
        return CrawlPolicy(
            name=SOURCE,
            user_agent=settings.site_audit_user_agent,
            robots_token="SEOPlatformSiteAudit",
            concurrency=concurrency,
            urls_per_minute=urls_per_minute,
            default_delay_seconds=max(0.0, 60.0 / urls_per_minute) if urls_per_minute else 2.0,
            max_urls=max_urls,
            max_depth=max_depth,
            reuse_ttl_seconds=settings.PAGE_REUSE_TTL_SECONDS,
            discover_external=False,
            stay_on_host=host,
            include_subdomains=include_subdomains,
            follow_nofollow=False,
            render_js=render_js,
            cache_assets=True,
        )

    async def start(
        self,
        *,
        project_id: str,
        start_url: str,
        max_urls: int | None = None,
        concurrency: int | None = None,
        urls_per_minute: float | None = None,
        max_depth: int | None = None,
        include_subdomains: bool = False,
        render_js: bool = False,
        run_in_background: bool = True,
    ) -> dict[str, Any]:
        normalized = normalize_url(start_url)
        if not normalized:
            raise ValueError("A valid public http(s) project URL is required")
        host = hostname_of(normalized)
        if not host:
            raise ValueError("Project URL is missing a hostname")
        store = get_store()
        crawl = await store.create_project_crawl(
            project_id=project_id,
            start_url=normalized,
            status="queued",
            max_urls=max_urls or settings.SITE_AUDIT_MAX_URLS,
            concurrency=concurrency or settings.SITE_AUDIT_CONCURRENCY,
            urls_per_minute=urls_per_minute or settings.SITE_AUDIT_URLS_PER_MINUTE,
            max_depth=max_depth,
            include_subdomains=include_subdomains,
            render_js=render_js,
        )
        crawl_id = str(crawl["id"])
        self.cancel_flags[crawl_id] = asyncio.Event()
        if run_in_background:
            self.tasks[crawl_id] = asyncio.create_task(self.run(crawl_id))
        else:
            await self.run(crawl_id)
            crawl = await store.get_project_crawl(crawl_id) or crawl
        return crawl

    async def cancel(self, crawl_id: str) -> dict[str, Any] | None:
        flag = self.cancel_flags.get(crawl_id)
        if flag:
            flag.set()
        store = get_store()
        crawl = await store.get_project_crawl(crawl_id)
        if not crawl:
            return None
        if crawl.get("status") in {"completed", "failed", "cancelled"}:
            return crawl
        return await store.update_project_crawl(crawl_id, status="cancelling")

    async def run(self, crawl_id: str) -> None:
        store = get_store()
        crawl = await store.get_project_crawl(crawl_id)
        if not crawl:
            return
        start_url = crawl["start_url"]
        host = hostname_of(start_url) or ""
        max_urls = int(crawl.get("max_urls") or settings.SITE_AUDIT_MAX_URLS)
        concurrency = int(crawl.get("concurrency") or settings.SITE_AUDIT_CONCURRENCY)
        urls_per_minute = float(crawl.get("urls_per_minute") or settings.SITE_AUDIT_URLS_PER_MINUTE)
        max_depth = crawl.get("max_depth")
        include_subdomains = bool(crawl.get("include_subdomains"))
        render_js = bool(crawl.get("render_js"))
        policy = self.policy(
            host=host,
            max_urls=max_urls,
            concurrency=concurrency,
            urls_per_minute=urls_per_minute,
            max_depth=int(max_depth) if max_depth is not None else None,
            include_subdomains=include_subdomains,
            render_js=render_js,
        )
        engine = SharedCrawlEngine(
            store=store,
            fetcher=get_fetcher("audit"),
            policy=policy,
        )
        await store.update_project_crawl(crawl_id, status="running", started_at=utcnow())
        queue: list[tuple[str, int]] = []
        seen: set[str] = set()

        async def enqueue(url: str, depth: int = 0) -> None:
            normalized = normalize_url(url)
            if not normalized or normalized in seen:
                return
            if not is_same_host(normalized, host, include_subdomains=include_subdomains):
                return
            if policy.max_depth is not None and depth > policy.max_depth:
                return
            if len(seen) >= max_urls:
                return
            seen.add(normalized)
            queue.append((normalized, depth))
            await store.enqueue(
                queue_name="site_audit",
                normalized_url=normalized,
                priority=0,
                depth=depth,
                source_crawler=SOURCE,
                project_crawl_id=crawl_id,
            )

        await enqueue(start_url, 0)
        await self._discover_sitemaps(engine, start_url, enqueue)
        crawled = 0
        in_flight = 0
        crawl_lock = asyncio.Lock()
        workers = max(1, concurrency)

        async def worker() -> None:
            nonlocal crawled, in_flight
            while True:
                if self.cancel_flags.get(crawl_id) and self.cancel_flags[crawl_id].is_set():
                    return
                current = None
                depth = 0
                async with crawl_lock:
                    if crawled >= max_urls:
                        return
                    if queue:
                        current, depth = queue.pop(0)
                        in_flight += 1
                    elif in_flight == 0:
                        return
                if current is None:
                    await asyncio.sleep(0.01)
                    continue
                try:
                    outcome = await engine.crawl_url(current, depth=depth, allow_reuse=True)
                    await save_audit_result(store, crawl_id=crawl_id, outcome=outcome)
                    async with crawl_lock:
                        if is_successful_crawl(outcome.status):
                            crawled += 1
                        for discovered in outcome.discovered_urls:
                            await enqueue(discovered, depth + 1)
                        await store.update_project_crawl(
                            crawl_id,
                            status="running",
                            urls_crawled=crawled,
                            urls_discovered=len(seen),
                        )
                finally:
                    async with crawl_lock:
                        in_flight -= 1

        try:
            await asyncio.gather(*(worker() for _ in range(workers)))
            results = await store.list_audit_results(crawl_id)
            for row in apply_crawl_wide_issues(results):
                await store.upsert_project_crawl_url(
                    crawl_id,
                    row.get("normalized_url") or (row.get("payload") or {}).get("url"),
                    payload=row.get("payload"),
                )
            if self.cancel_flags.get(crawl_id) and self.cancel_flags[crawl_id].is_set():
                await store.update_project_crawl(
                    crawl_id,
                    status="cancelled",
                    urls_crawled=crawled,
                    urls_discovered=len(seen),
                    finished_at=utcnow(),
                )
                return
            await store.update_project_crawl(
                crawl_id,
                status="completed",
                urls_crawled=crawled,
                urls_discovered=len(seen),
                finished_at=utcnow(),
            )
        except Exception as exc:
            await store.update_project_crawl(
                crawl_id,
                status="failed",
                error=str(exc),
                urls_crawled=crawled,
                urls_discovered=len(seen),
                finished_at=utcnow(),
            )

    async def _discover_sitemaps(self, engine: SharedCrawlEngine, start_url: str, enqueue) -> None:
        async def allowed(url: str) -> bool:
            ok, _ = await engine.robots.allowed(url)
            return ok

        pages = await discover_sitemap_page_urls(
            engine.fetcher,
            start_url,
            robots_allowed=allowed,
            host=hostname_of(start_url),
        )
        for page_url in pages:
            await enqueue(page_url, 1)


_audit_crawler = SiteAuditCrawler()


def get_site_audit_crawler() -> SiteAuditCrawler:
    return _audit_crawler


def reset_site_audit_crawler() -> SiteAuditCrawler:
    global _audit_crawler
    _audit_crawler = SiteAuditCrawler()
    return _audit_crawler
