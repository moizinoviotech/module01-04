"""Regression tests for crawl status, robots failures, queues, and security."""
from __future__ import annotations

import asyncio

import pytest

from features.global_crawler.crawler import get_global_crawler, reset_global_crawler
from shared.crawler.crawl_manager import SharedCrawlEngine
from shared.crawler.fetcher import MappingFetcher
from shared.crawler.models import CrawlPolicy
from shared.crawler.robots import RobotsClient, parse_robots_txt, policy_for_status
from shared.crawler.runtime import set_fetcher
from shared.crawler.statuses import (
    BLOCKED_BY_ROBOTS,
    BLOCKED_BY_SSRF,
    FAILED,
    FETCHED_SUCCESSFULLY,
    ROBOTS_UNAVAILABLE,
)
from shared.crawler.store import MemoryStore, PostgresStore, get_store, init_store, merge_url_record
from config import settings, validate_runtime_settings


ADMIN = {"X-Crawler-Admin-Secret": "test-crawler-admin-secret"}
PUBLIC_RESOLVER = lambda hostname: ["1.1.1.1"]  # noqa: E731


def _policy() -> CrawlPolicy:
    return CrawlPolicy(
        name="SEOPlatformBot",
        user_agent="SEOPlatformBot/1.0",
        robots_token="SEOPlatformBot",
        default_delay_seconds=0,
        urls_per_minute=600,
    )


@pytest.mark.asyncio
async def test_ssrf_blocked_url_is_not_counted_as_success(mapping_fetcher):
    status = await get_global_crawler().start(
        ["http://127.0.0.1/"],
        max_urls=1,
        run_in_background=False,
    )
    history = await get_store().list_history()
    assert status["urls_crawled"] == 0
    assert status["urls_failed"] >= 1
    assert any(row.get("crawl_status") == BLOCKED_BY_SSRF for row in history)
    pages = await get_store().list_pages()
    assert pages == []


@pytest.mark.asyncio
async def test_robots_denied_url_is_not_counted_as_success():
    fetcher = MappingFetcher(
        {
            "https://example.com/robots.txt": {
                "status_code": 200,
                "content_type": "text/plain",
                "content": "User-agent: *\nDisallow: /\n",
            },
            "https://example.com/": {
                "status_code": 200,
                "content_type": "text/html",
                "content": "<html><head><title>Nope</title></head><body>secret</body></html>",
            },
        },
        resolver=PUBLIC_RESOLVER,
    )
    set_fetcher("global", fetcher)
    status = await get_global_crawler().start(
        ["https://example.com/"],
        max_urls=1,
        run_in_background=False,
    )
    history = await get_store().list_history()
    assert status["urls_crawled"] == 0
    assert any(row.get("crawl_status") == BLOCKED_BY_ROBOTS for row in history)


@pytest.mark.asyncio
async def test_http_failure_is_not_counted_as_success():
    fetcher = MappingFetcher(
        {
            "https://example.com/robots.txt": {
                "status_code": 404,
                "content_type": "text/plain",
                "content": "missing",
            },
            "https://example.com/": {
                "status_code": 500,
                "content_type": "text/html",
                "content": "error",
            },
        },
        resolver=PUBLIC_RESOLVER,
    )
    set_fetcher("global", fetcher)
    status = await get_global_crawler().start(
        ["https://example.com/"],
        max_urls=1,
        run_in_background=False,
    )
    history = await get_store().list_history()
    assert status["urls_crawled"] == 0
    assert any(row.get("crawl_status") == FAILED for row in history)


@pytest.mark.asyncio
async def test_successful_fetch_counts_as_success(mapping_fetcher):
    status = await get_global_crawler().start(
        ["https://example.com/"],
        max_urls=1,
        run_in_background=False,
    )
    history = await get_store().list_history()
    assert status["urls_crawled"] == 1
    assert any(row.get("crawl_status") == FETCHED_SUCCESSFULLY for row in history)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("robots_payload", "expected_state"),
    [
        ({"status_code": 200, "content_type": "text/plain", "content": "User-agent: *\nAllow: /\n"}, "fetched_successfully"),
        ({"status_code": 404, "content_type": "text/plain", "content": "missing"}, "not_found"),
        ({"error": "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"}, "fetch_error"),
        ({"error": "timeout"}, "temporarily_unavailable"),
        ({"status_code": 503, "content_type": "text/plain", "content": "unavailable"}, "temporarily_unavailable"),
        ({"status_code": 200, "content_type": "text/html", "content": "<html><body>not robots</body></html>"}, "invalid_response"),
    ],
)
async def test_robots_fetch_states(robots_payload, expected_state):
    fetcher = MappingFetcher(
        {"https://example.com/robots.txt": robots_payload},
        resolver=PUBLIC_RESOLVER,
    )
    client = RobotsClient(fetcher, "SEOPlatformBot")
    policy = await client.policy_for("https://example.com/")
    assert policy.fetch_state == expected_state
    if expected_state in {"temporarily_unavailable", "fetch_error", "invalid_response"}:
        allowed, _ = await client.allowed("https://example.com/")
        assert allowed is False
        assert policy.deny_all is False


@pytest.mark.asyncio
async def test_robots_fetch_failure_is_retrying_not_success():
    fetcher = MappingFetcher(
        {
            "https://example.com/robots.txt": {
                "error": "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"
            },
            "https://example.com/": {
                "status_code": 200,
                "content_type": "text/html",
                "content": "<html><head><title>Home</title></head><body>Hi</body></html>",
            },
        },
        resolver=PUBLIC_RESOLVER,
    )
    set_fetcher("global", fetcher)
    status = await get_global_crawler().start(
        ["https://example.com/"],
        max_urls=1,
        run_in_background=False,
    )
    history = await get_store().list_history()
    queue = await get_store().list_queue("global")
    assert status["urls_crawled"] == 0
    assert any(row.get("crawl_status") == ROBOTS_UNAVAILABLE for row in history)
    assert any(item.get("status") in {"retrying", "failed"} for item in queue)
    assert "https://example.com/" not in fetcher.calls


def test_malformed_html_robots_is_invalid():
    policy = parse_robots_txt("<html><body>error</body></html>", "SEOPlatformBot")
    assert policy.fetch_state == "invalid_response"


def test_valid_robots_still_enforced():
    policy = parse_robots_txt("User-agent: *\nDisallow: /private\n", "SEOPlatformBot")
    assert policy.fetch_state == "fetched_successfully"
    assert policy.can_fetch("https://example.com/private") is False
    missing = policy_for_status(404, "SEOPlatformBot")
    assert missing.can_fetch("https://example.com/private") is True


@pytest.mark.asyncio
async def test_consecutive_runs_reset_counters(mapping_fetcher):
    crawler = get_global_crawler()
    first = await crawler.start(["https://example.com/"], max_urls=1, run_in_background=False)
    assert first["urls_crawled"] == 1
    history_after_first = len(await get_store().list_history())
    reset_global_crawler()
    crawler = get_global_crawler()
    second = await crawler.start(["https://example.com/"], max_urls=1, run_in_background=False)
    assert second["urls_crawled"] == 1
    assert second["run_id"] == 1
    assert len(await get_store().list_history()) >= history_after_first


@pytest.mark.asyncio
async def test_queue_deduplicates_pending_and_reschedules_completed():
    store = get_store()
    first = await store.enqueue(
        queue_name="global",
        normalized_url="https://example.com/",
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    second = await store.enqueue(
        queue_name="global",
        normalized_url="https://example.com/",
        priority=5,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    assert first["id"] == second["id"]
    await store.update_queue_item(first["id"], status="done")
    unchanged = await store.enqueue(
        queue_name="global",
        normalized_url="https://example.com/",
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
    )
    assert unchanged["id"] == first["id"]
    assert unchanged["status"] == "done"
    recrawled = await store.enqueue(
        queue_name="global",
        normalized_url="https://example.com/",
        priority=1,
        depth=0,
        source_crawler="SEOPlatformBot",
        recrawl=True,
    )
    assert recrawled["id"] == first["id"]
    assert recrawled["status"] == "pending"
    rows = [item for item in await store.list_queue("global") if item["normalized_url"] == "https://example.com/"]
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_concurrent_enqueue_does_not_duplicate():
    store = MemoryStore()

    async def add() -> dict:
        return await store.enqueue(
            queue_name="global",
            normalized_url="https://example.com/about",
            priority=1,
            depth=1,
            source_crawler="SEOPlatformBot",
        )

    results = await asyncio.gather(*[add() for _ in range(20)])
    ids = {row["id"] for row in results}
    assert len(ids) == 1
    rows = await store.list_queue("global")
    assert len(rows) == 1


def test_merge_url_record_preserves_crawled_status_and_fields():
    existing = {
        "id": "url-1",
        "normalized_url": "https://example.com/",
        "crawl_status": FETCHED_SUCCESSFULLY,
        "last_http_status": 200,
        "error_count": 2,
        "is_seed": True,
        "inlink_count": 4,
        "last_crawled_at": "yesterday",
        "depth": 0,
    }
    merged = merge_url_record(
        existing,
        "https://example.com/",
        {"crawl_status": "discovered", "hostname": "example.com"},
    )
    assert merged["crawl_status"] == FETCHED_SUCCESSFULLY
    assert merged["last_http_status"] == 200
    assert merged["error_count"] == 2
    assert merged["is_seed"] is True
    assert merged["inlink_count"] == 4
    updated = merge_url_record(
        merged,
        "https://example.com/",
        {
            "last_http_status": 204,
            "error_count": 3,
            "is_seed": False,
            "inlink_count": 9,
        },
    )
    assert updated["last_http_status"] == 204
    assert updated["error_count"] == 3
    assert updated["is_seed"] is True
    assert updated["inlink_count"] == 9


@pytest.mark.asyncio
async def test_memory_upsert_url_persists_required_fields():
    store = get_store()
    await store.upsert_url(
        "https://example.com/",
        crawl_status=FETCHED_SUCCESSFULLY,
        last_http_status=200,
        error_count=1,
        is_seed=True,
        inlink_count=7,
    )
    row = await store.get_url("https://example.com/")
    assert row["last_http_status"] == 200
    assert row["error_count"] == 1
    assert row["is_seed"] is True
    assert row["inlink_count"] == 7
    await store.upsert_url("https://example.com/", crawl_status="discovered")
    preserved = await store.get_url("https://example.com/")
    assert preserved["crawl_status"] == FETCHED_SUCCESSFULLY
    assert preserved["last_http_status"] == 200


def test_global_start_requires_admin_secret(client, mapping_fetcher):
    denied = client.post("/api/crawler/global/start", json={"seeds": ["https://example.com/"], "max_urls": 1})
    assert denied.status_code == 401
    allowed = client.post(
        "/api/crawler/global/start",
        json={"seeds": ["https://example.com/"], "max_urls": 1},
        headers=ADMIN,
    )
    assert allowed.status_code == 200


def test_production_rejects_placeholder_jwt():
    fake = settings.__class__(DEBUG=False, JWT_SECRET="replace-with-a-long-random-secret")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_runtime_settings(fake)


@pytest.mark.asyncio
async def test_production_init_store_does_not_fall_back_to_memory(monkeypatch):
    monkeypatch.setattr(settings, "USE_MEMORY_STORE", False)
    monkeypatch.setenv("USE_MEMORY_STORE", "false")
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    with pytest.raises(Exception, match="DATABASE_URL"):
        await init_store()


def test_site_audit_dev_fixture_and_end_to_end(client, mapping_fetcher):
    fixture = client.post("/api/dev/fixtures/site-audit")
    assert fixture.status_code == 200
    payload = fixture.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    started = client.post(
        "/api/crawler/audit/start",
        json={
            "project_id": payload["project_id"],
            "url": "https://example.com/",
            "max_urls": 5,
            "urls_per_minute": 600,
        },
        headers=headers,
    )
    assert started.status_code == 200
    crawl_id = started.json()["crawl_id"]
    status = client.get(f"/api/crawler/audit/{crawl_id}/status", headers=headers)
    results = client.get(f"/api/crawler/audit/{crawl_id}/results", headers=headers)
    assert status.status_code == 200
    assert results.status_code == 200
    unauthenticated = client.post(
        "/api/crawler/audit/start",
        json={"project_id": payload["project_id"], "url": "https://example.com/"},
    )
    assert unauthenticated.status_code == 401


@pytest.mark.asyncio
async def test_memory_upsert_domain_defaults_url_count():
    store = MemoryStore()
    row = await store.upsert_domain("defaults.example")
    assert row["url_count"] == 0
    updated = await store.upsert_domain("defaults.example", url_count=4)
    assert updated["url_count"] == 4
    preserved = await store.upsert_domain("defaults.example")
    assert preserved["url_count"] == 4


@pytest.mark.asyncio
@pytest.mark.skipif(not settings.DATABASE_URL, reason="DATABASE_URL is required for Postgres domain upsert")
async def test_postgres_upsert_domain_defaults_url_count():
    store = PostgresStore(settings.DATABASE_URL)
    if not await store.tables_ready():
        pytest.skip("crawler tables are not available")
    hostname = "domain-default.test"
    await store._execute("DELETE FROM domains WHERE hostname = %s", (hostname,))
    try:
        row = await store.upsert_domain(hostname)
        assert row["hostname"] == hostname
        assert int(row["url_count"]) == 0
        updated = await store.upsert_domain(hostname, url_count=7)
        assert int(updated["url_count"]) == 7
        preserved = await store.upsert_domain(hostname, last_crawled_at=None)
        assert int(preserved["url_count"]) == 7
    finally:
        await store._execute("DELETE FROM domains WHERE hostname = %s", (hostname,))
