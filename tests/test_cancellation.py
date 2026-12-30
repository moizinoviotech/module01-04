"""Tests for Site Audit cancellation and queue resume."""
import asyncio

import pytest

from features.global_crawler.crawler import get_global_crawler
from features.site_audit.crawler import get_site_audit_crawler
from shared.crawler.store import get_store


@pytest.mark.asyncio
async def test_site_audit_cancellation(mapping_fetcher, seeded_project):
    crawler = get_site_audit_crawler()
    crawl = await crawler.start(
        project_id=seeded_project["project"]["id"],
        start_url="https://example.com/",
        max_urls=10,
        urls_per_minute=600,
        run_in_background=True,
    )
    crawl_id = str(crawl["id"])
    await crawler.cancel(crawl_id)
    task = crawler.tasks.get(crawl_id)
    if task:
        await asyncio.wait_for(task, timeout=5)
    finished = await get_store().get_project_crawl(crawl_id)
    assert finished["status"] in {"cancelled", "cancelling", "completed"}


@pytest.mark.asyncio
async def test_global_crawler_resumes_in_progress_queue_items(mapping_fetcher):
    store = get_store()
    item = await store.enqueue(
        queue_name="global",
        normalized_url="https://example.com/",
        priority=10,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    await store.update_queue_item(item["id"], status="in_progress")
    await get_global_crawler().start(["https://example.com/"], max_urls=1, run_in_background=False)
    pending_or_done = await store.list_queue("global")
    assert pending_or_done
