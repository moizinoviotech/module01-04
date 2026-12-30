"""Tests for the global crawler, priority, and shared indexing."""
import pytest

from features.global_crawler.crawler import get_global_crawler
from features.global_crawler.priority import compute_priority
from shared.crawler.store import get_store


def test_priority_prefers_seeds_homepages_and_inlinks():
    seed = compute_priority(url="https://example.com/", depth=0, is_seed=True, inlink_count=0)
    deep = compute_priority(url="https://example.com/a/b/c", depth=4, is_seed=False, inlink_count=0)
    linked = compute_priority(url="https://example.com/popular", depth=1, inlink_count=25)
    unpopular = compute_priority(url="https://example.com/obscure", depth=1, inlink_count=0)
    assert seed > deep
    assert linked > unpopular


@pytest.mark.asyncio
async def test_global_crawler_discovers_links_and_external_domains(mapping_fetcher):
    crawler = get_global_crawler()
    status = await crawler.start(
        ["https://example.com/"],
        max_urls=10,
        run_in_background=False,
    )
    store = get_store()
    urls = {row["normalized_url"] for row in await store.list_urls()}
    domains = {row["hostname"] for row in await store.list_domains()}
    links = await store.list_links()
    pages = await store.list_pages()

    assert "https://example.com/" in urls
    assert "https://example.com/about" in urls
    assert "https://other.test/out" in urls
    assert "example.com" in domains
    assert "other.test" in domains
    assert pages
    assert any(link["source_url"] == "https://example.com/" for link in links)
    assert status["urls_crawled"] >= 2


@pytest.mark.asyncio
async def test_global_crawler_reuses_fresh_page_data(mapping_fetcher):
    crawler = get_global_crawler()
    await crawler.start(["https://example.com/"], max_urls=1, run_in_background=False)
    first_calls = list(mapping_fetcher.calls)
    from features.global_crawler.crawler import reset_global_crawler

    reset_global_crawler()
    crawler = get_global_crawler()
    await crawler.start(["https://example.com/"], max_urls=1, run_in_background=False)
    history = await get_store().list_history()
    reused = [row for row in history if row.get("reused")]
    assert reused
    # robots.txt may be requested again, but a fresh homepage should not be refetched.
    page_fetches = [url for url in mapping_fetcher.calls[len(first_calls) :] if url == "https://example.com/"]
    assert page_fetches == []


def test_global_endpoints(client, mapping_fetcher):
    start = client.post(
        "/api/crawler/global/start",
        json={"seeds": ["https://example.com/"], "max_urls": 5},
        headers={"X-Crawler-Admin-Secret": "test-crawler-admin-secret"},
    )
    assert start.status_code == 200
    status = client.get("/api/crawler/global/status")
    queue = client.get("/api/crawler/global/queue")
    stats = client.get("/api/crawler/global/stats")
    assert status.status_code == 200
    assert queue.status_code == 200
    assert stats.status_code == 200
    assert "urls" in stats.json()
