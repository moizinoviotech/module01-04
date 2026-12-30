"""Write global crawl outcomes into the shared public index."""
from __future__ import annotations

from typing import Any

from features.global_crawler.priority import compute_priority
from shared.crawler.models import CrawlOutcome, utcnow
from shared.crawler.statuses import BLOCKED_BY_SSRF, FAILED
from shared.crawler.store import CrawlStore
from shared.crawler.url_normalizer import hostname_of, origin_of


async def register_discovered_url(
    store: CrawlStore,
    url: str,
    *,
    depth: int,
    source_crawler: str,
    is_seed: bool = False,
    queue_name: str = "global",
    recrawl: bool = False,
) -> dict[str, Any] | None:
    """Add a normalized URL to the central registry and global queue."""
    host = hostname_of(url)
    if host:
        await store.upsert_domain(host)
        origin = origin_of(url)
        if origin:
            await store.upsert_website(origin, hostname=host)
    existing = await store.get_url(url)
    url_row = await store.upsert_url(
        url,
        hostname=host,
        source_crawler=source_crawler,
        crawl_status=existing.get("crawl_status") if existing else "queued",
        depth=min(depth, int(existing.get("depth") or depth)) if existing else depth,
        is_seed=is_seed or bool(existing.get("is_seed") if existing else False),
    )
    priority = compute_priority(
        url=url,
        depth=int(url_row.get("depth") or depth),
        inlink_count=int(url_row.get("inlink_count") or 0),
        is_seed=bool(url_row.get("is_seed") or is_seed),
        last_crawled_at=url_row.get("last_crawled_at"),
        error_count=int(url_row.get("error_count") or 0),
    )
    return await store.enqueue(
        queue_name=queue_name,
        normalized_url=url,
        priority=priority,
        depth=depth,
        source_crawler=source_crawler,
        project_crawl_id=None,
        is_seed=is_seed,
        recrawl=recrawl or is_seed,
    )


async def index_outcome(store: CrawlStore, outcome: CrawlOutcome, *, depth: int) -> None:
    """Persist discovery from a crawled page into the shared URL registry."""
    await store.upsert_url(
        outcome.normalized_url,
        crawl_status=outcome.status,
        last_http_status=outcome.http_status,
        last_crawled_at=utcnow(),
        error_count=(
            int(((await store.get_url(outcome.normalized_url)) or {}).get("error_count") or 0)
            + (1 if outcome.status in {FAILED, BLOCKED_BY_SSRF} else 0)
        ),
    )
    for discovered in outcome.discovered_urls:
        await register_discovered_url(
            store,
            discovered,
            depth=depth + 1,
            source_crawler="SEOPlatformBot",
        )
    for external in outcome.external_urls:
        host = hostname_of(external)
        if host:
            await store.upsert_domain(host, discovered_from=outcome.normalized_url)
        await register_discovered_url(
            store,
            external,
            depth=0,
            source_crawler="SEOPlatformBot",
        )
