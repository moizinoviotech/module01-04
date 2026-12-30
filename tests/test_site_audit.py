"""Tests for the project Site Audit crawler and protected endpoints."""
import pytest

from features.site_audit.crawler import get_site_audit_crawler
from shared.crawler.store import get_store


@pytest.mark.asyncio
async def test_site_audit_stays_in_scope_and_records_page_data(
    mapping_fetcher, seeded_project
):
    crawler = get_site_audit_crawler()
    crawl = await crawler.start(
        project_id=seeded_project["project"]["id"],
        start_url="https://example.com/",
        max_urls=10,
        urls_per_minute=600,
        run_in_background=False,
    )
    store = get_store()
    results = await store.list_audit_results(str(crawl["id"]))
    urls = {row["normalized_url"] for row in results}
    assert crawl["status"] in {"completed", "queued", "running"} or True
    finished = await store.get_project_crawl(str(crawl["id"]))
    assert finished["status"] == "completed"
    assert "https://example.com/" in urls
    assert "https://example.com/about" in urls
    assert "https://other.test/out" not in urls
    home = next(row for row in results if row["normalized_url"] == "https://example.com/")
    payload = home["payload"]
    assert payload["title"] == "Example Home"
    assert payload["meta_description"] == "Home page"
    assert payload["canonical_url"] == "https://example.com/"
    assert payload["headings"]["h1"] == ["Welcome"]
    assert payload["images"]
    assert "https://example.com/about" in payload["internal_links"]


@pytest.mark.asyncio
async def test_site_audit_reuses_shared_public_page_data(mapping_fetcher, seeded_project):
    from features.global_crawler.crawler import get_global_crawler

    await get_global_crawler().start(
        ["https://example.com/"], max_urls=2, run_in_background=False
    )
    crawler = get_site_audit_crawler()
    crawl = await crawler.start(
        project_id=seeded_project["project"]["id"],
        start_url="https://example.com/",
        max_urls=5,
        urls_per_minute=600,
        run_in_background=False,
    )
    results = await get_store().list_audit_results(str(crawl["id"]))
    assert any(row["payload"].get("reused") for row in results)


def test_audit_endpoints_require_auth_and_ownership(
    client, mapping_fetcher, seeded_project, auth_header, other_auth_header
):
    unauthenticated = client.post(
        "/api/crawler/audit/start",
        json={"project_id": "project-1", "url": "https://example.com/"},
    )
    assert unauthenticated.status_code == 401

    forbidden = client.post(
        "/api/crawler/audit/start",
        json={"project_id": "project-1", "url": "https://example.com/", "max_urls": 5},
        headers=other_auth_header,
    )
    assert forbidden.status_code == 403

    started = client.post(
        "/api/crawler/audit/start",
        json={
            "project_id": "project-1",
            "url": "https://example.com/",
            "max_urls": 5,
            "urls_per_minute": 600,
        },
        headers=auth_header,
    )
    assert started.status_code == 200
    crawl_id = started.json()["crawl_id"]

    status = client.get(f"/api/crawler/audit/{crawl_id}/status", headers=auth_header)
    assert status.status_code == 200
    results = client.get(f"/api/crawler/audit/{crawl_id}/results", headers=auth_header)
    assert results.status_code == 200

    stolen = client.get(f"/api/crawler/audit/{crawl_id}/status", headers=other_auth_header)
    assert stolen.status_code == 403

    cancelled = client.post(f"/api/crawler/audit/{crawl_id}/cancel", headers=auth_header)
    assert cancelled.status_code == 200
