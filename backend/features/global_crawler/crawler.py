"""Continuous incremental global web crawler (SEOPlatformBot)."""
from __future__ import annotations

import asyncio
from typing import Any

from config import settings
from features.global_crawler.indexer import index_outcome, register_discovered_url
from features.global_crawler.priority import compute_priority
from shared.crawler.crawl_manager import SharedCrawlEngine
from shared.crawler.data_reuse import is_fresh
from shared.crawler.models import CrawlPolicy, utcnow
from shared.crawler.runtime import get_fetcher
from shared.crawler.statuses import is_retryable_outcome, is_successful_crawl
from shared.crawler.store import get_store
from shared.crawler.url_discovery import discover_sitemap_page_urls
from shared.crawler.url_normalizer import hostname_of, normalize_url

QUEUE_NAME = "global"
SOURCE = "SEOPlatformBot"


class GlobalCrawler:
    """Limited, measurable public-web crawler with its own queue and policy."""

    def __init__(self) -> None:
        self.running = False
        self.stop_requested = False
        self.task: asyncio.Task[None] | None = None
        self.started_at = None
        self.urls_crawled = 0
        self.urls_failed = 0
        self.urls_skipped = 0
        self.urls_blocked = 0
        self.max_urls: int | None = None
        self.last_error: str | None = None
        self.render_js = False
        self.run_id = 0

    def policy(self) -> CrawlPolicy:
        return CrawlPolicy(
            name=SOURCE,
            user_agent=settings.global_user_agent,
            robots_token="SEOPlatformBot",
            concurrency=settings.GLOBAL_CONCURRENCY,
            urls_per_minute=60.0,
            default_delay_seconds=0.0 if settings.DEBUG else 1.0,
            max_depth=settings.GLOBAL_MAX_DEPTH,
            reuse_ttl_seconds=settings.PAGE_REUSE_TTL_SECONDS,
            discover_external=True,
            follow_nofollow=False,
            render_js=self.render_js,
            cache_assets=True,
        )

    async def start(
        self,
        seeds: list[str] | None = None,
        *,
        max_urls: int | None = None,
        run_in_background: bool = True,
        render_js: bool = False,
    ) -> dict[str, Any]:
        store = get_store()
        self.render_js = render_js
        await self._resume_interrupted(store)
        seed_urls = seeds or settings.GLOBAL_SEED_URLS
        normalized_seeds = []
        for seed in seed_urls:
            normalized = normalize_url(seed)
            if not normalized:
                continue
            normalized_seeds.append(normalized)
            await register_discovered_url(
                store,
                normalized,
                depth=0,
                source_crawler=SOURCE,
                is_seed=True,
            )
            await self._discover_seed_sitemaps(normalized)
        pending_now = await store.list_queue(QUEUE_NAME, status="pending")
        pending_now.extend(await store.list_queue(QUEUE_NAME, status="retrying"))
        if not normalized_seeds and not pending_now:
            recrawl = await self._due_recrawls()
            if not recrawl:
                return {
                    "status": "idle",
                    "message": "No seed URLs or due recrawls were available.",
                    "seeds": [],
                }
        self.max_urls = max_urls
        self.stop_requested = False
        self.last_error = None
        if self.running:
            return await self.status()
        self.urls_crawled = 0
        self.urls_failed = 0
        self.urls_skipped = 0
        self.urls_blocked = 0
        self.run_id += 1
        self.running = True
        self.started_at = utcnow()
        if run_in_background:
            self.task = asyncio.create_task(self._run_loop())
        else:
            await self._run_loop()
        return await self.status()

    async def stop(self) -> None:
        self.stop_requested = True
        if self.task:
            await self.task
        self.running = False

    async def status(self) -> dict[str, Any]:
        store = get_store()
        pending = await store.list_queue(QUEUE_NAME, status="pending")
        stats = await store.stats()
        return {
            "crawler": SOURCE,
            "user_agent": settings.global_user_agent,
            "running": self.running,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "run_id": self.run_id,
            "urls_crawled": self.urls_crawled,
            "urls_failed": self.urls_failed,
            "urls_skipped": self.urls_skipped,
            "urls_blocked": self.urls_blocked,
            "queue_pending": len(pending),
            "last_error": self.last_error,
            "index": stats,
        }

    async def queue(self, limit: int = 100) -> list[dict[str, Any]]:
        items = await get_store().list_queue(QUEUE_NAME)
        serialized = []
        for item in items[:limit]:
            serialized.append(
                {
                    "id": item.get("id"),
                    "url": item.get("normalized_url"),
                    "priority": item.get("priority"),
                    "depth": item.get("depth"),
                    "status": item.get("status"),
                    "source_crawler": item.get("source_crawler"),
                }
            )
        return serialized

    async def stats(self) -> dict[str, Any]:
        store = get_store()
        payload = await store.stats()
        payload.update(
            {
                "crawler": SOURCE,
                "run_id": self.run_id,
                "urls_crawled_this_run": self.urls_crawled,
                "urls_failed_this_run": self.urls_failed,
                "urls_skipped_this_run": self.urls_skipped,
                "urls_blocked_this_run": self.urls_blocked,
                "running": self.running,
            }
        )
        return payload

    async def _due_recrawls(self) -> list[str]:
        due: list[str] = []
        store = get_store()
        for url_row in await store.list_urls():
            page = await store.get_page_by_url(url_row["normalized_url"])
            ttl = int((page or {}).get("freshness_seconds") or settings.PAGE_REUSE_TTL_SECONDS)
            last = (page or {}).get("last_crawled_at") or url_row.get("last_crawled_at")
            if last and is_fresh(last, ttl):
                continue
            if url_row.get("crawl_status") in {None, "queued", "discovered", "blocked_by_ssrf"}:
                continue
            due.append(url_row["normalized_url"])
            await register_discovered_url(
                store,
                url_row["normalized_url"],
                depth=int(url_row.get("depth") or 0),
                source_crawler=SOURCE,
                is_seed=bool(url_row.get("is_seed")),
                recrawl=True,
            )
        return due

    async def _next_item(self) -> dict[str, Any] | None:
        pending = await get_store().list_queue(QUEUE_NAME, status="pending")
        pending.extend(await get_store().list_queue(QUEUE_NAME, status="retrying"))
        if not pending and self.max_urls is None:
            await self._due_recrawls()
            pending = await get_store().list_queue(QUEUE_NAME, status="pending")
            pending.extend(await get_store().list_queue(QUEUE_NAME, status="retrying"))
        if not pending:
            return None
        pending.sort(
            key=lambda item: (
                -float(
                    item.get("priority")
                    or compute_priority(url=item["normalized_url"], depth=int(item.get("depth") or 0))
                ),
                str(item.get("created_at") or ""),
            )
        )
        return pending[0]

    async def _run_loop(self) -> None:
        store = get_store()
        engine = SharedCrawlEngine(
            store=store,
            fetcher=get_fetcher("global"),
            policy=self.policy(),
        )
        try:
            while not self.stop_requested:
                if self.max_urls is not None and self.urls_crawled >= self.max_urls:
                    break
                item = await self._next_item()
                if item is None:
                    if self.max_urls is not None or not self.task:
                        break
                    await asyncio.sleep(5)
                    continue
                await store.update_queue_item(item["id"], status="in_progress")
                try:
                    outcome = await engine.crawl_url(
                        item["normalized_url"],
                        depth=int(item.get("depth") or 0),
                    )
                    await index_outcome(store, outcome, depth=int(item.get("depth") or 0))
                    retry_count = int(item.get("retry_count") or 0)
                    if is_retryable_outcome(outcome.status) and retry_count < settings.FAILED_URL_MAX_RETRIES:
                        await store.update_queue_item(
                            item["id"],
                            status="retrying",
                            retry_count=retry_count + 1,
                        )
                    elif is_successful_crawl(outcome.status):
                        await store.update_queue_item(item["id"], status="done")
                    elif outcome.status in {"skipped"}:
                        await store.update_queue_item(item["id"], status="skipped")
                    else:
                        await store.update_queue_item(item["id"], status="failed")
                    if is_successful_crawl(outcome.status):
                        self.urls_crawled += 1
                    elif outcome.status in {"blocked_by_ssrf", "blocked_by_robots"}:
                        self.urls_blocked += 1
                        self.urls_failed += 1
                    elif outcome.status == "skipped":
                        self.urls_skipped += 1
                    else:
                        self.urls_failed += 1
                except Exception as exc:  # keep the worker alive
                    self.last_error = str(exc)
                    self.urls_failed += 1
                    retry_count = int(item.get("retry_count") or 0)
                    if retry_count < settings.FAILED_URL_MAX_RETRIES:
                        await store.update_queue_item(
                            item["id"], status="pending", retry_count=retry_count + 1
                        )
                    else:
                        await store.update_queue_item(item["id"], status="failed")
        finally:
            self.running = False

    async def _resume_interrupted(self, store) -> None:
        for item in await store.list_queue(QUEUE_NAME, status="in_progress"):
            await store.update_queue_item(item["id"], status="pending")

    async def _discover_seed_sitemaps(self, seed_url: str) -> None:
        store = get_store()
        pending = await store.list_queue(QUEUE_NAME, status="pending")
        if len(pending) >= settings.GLOBAL_QUEUE_LIMIT:
            return
        fetcher = get_fetcher("global")
        engine = SharedCrawlEngine(store=store, fetcher=fetcher, policy=self.policy())

        async def allowed(url: str) -> bool:
            ok, _ = await engine.robots.allowed(url)
            return ok

        pages = await discover_sitemap_page_urls(
            fetcher,
            seed_url,
            robots_allowed=allowed,
            host=None,
        )
        for page_url in pages:
            pending = await store.list_queue(QUEUE_NAME, status="pending")
            if len(pending) >= settings.GLOBAL_QUEUE_LIMIT:
                break
            host = hostname_of(page_url)
            if host:
                await store.upsert_domain(host)
            await register_discovered_url(
                store,
                page_url,
                depth=1,
                source_crawler=SOURCE,
            )


_crawler = GlobalCrawler()


def get_global_crawler() -> GlobalCrawler:
    return _crawler


def reset_global_crawler() -> GlobalCrawler:
    global _crawler
    _crawler = GlobalCrawler()
    return _crawler
