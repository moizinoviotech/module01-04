"""Tests for Module 03 AH-M10 SEO Toolbar and free checkers."""
from __future__ import annotations

import pytest

from modules.module_03_technical_audit.bot_analytics.repository import reset_bot_repository
from modules.module_03_technical_audit.indexnow.repository import reset_indexnow_repository
from modules.module_03_technical_audit.seo_patches.repository import reset_patch_repository
from modules.module_03_technical_audit.seo_toolbar.inspect import crawl_time_difference
from modules.module_03_technical_audit.seo_toolbar.service import get_toolbar_service, reset_toolbar_service
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_03_toolbar():
    reset_store()
    reset_bot_repository()
    reset_patch_repository()
    reset_indexnow_repository()
    reset_toolbar_service()
    yield


async def seed_index():
    store = get_store()

    async def seed(url, hostname, title, meta, html, status=200, crawled_at="2027-01-01T10:00:00+00:00"):
        domain = await store.upsert_domain(hostname, url_count=1)
        url_row = await store.upsert_url(
            url, hostname=hostname, scheme="https", domain_id=domain["id"],
            crawl_status="fetched_successfully", inlink_count=0,
        )
        await store.upsert_page(
            url_row["id"], http_status=status, title=title, meta_description=meta,
            headings={"h1": ["Coffee guide"]}, html=html, final_url=url,
            last_crawled_at=crawled_at,
        )

    await seed(
        "https://coffee.example/guide",
        "coffee.example",
        "Coffee brewing guide",
        "How to brew coffee",
        "<html><body><h1>Coffee guide</h1><p>The best coffee beans for espresso brewing. Coffee tips daily.</p></body></html>",
    )
    await seed(
        "https://coffee.example/broken-target",
        "coffee.example",
        "Gone",
        "",
        "<html><body><p>gone</p></body></html>",
        status=404,
    )
    await store.upsert_link("https://coffee.example/guide", "https://coffee.example/broken-target", anchor_text="old page")
    await store.upsert_link("https://news.example/story", "https://coffee.example/guide", anchor_text="coffee guide")
    await store.upsert_link("https://other.example/post", "https://coffee.example/guide", anchor_text="coffee guide", nofollow=True)


def test_crawl_time_difference_flags_threshold():
    same = crawl_time_difference("2027-01-01T10:00:00+00:00", "2027-01-01T12:00:00+00:00")
    assert same["comparable"] and not same["crawl_times_differ"]
    assert same["difference_hours"] == 2.0
    far = crawl_time_difference("2027-01-01T10:00:00+00:00", "2027-01-03T10:00:00+00:00")
    assert far["crawl_times_differ"] and far["difference_hours"] == 48.0
    missing = crawl_time_difference(None, "2027-01-01T10:00:00+00:00")
    assert not missing["comparable"] and missing["reason"] == "missing_timestamp"


@pytest.mark.asyncio
async def test_toolbar_inspect_and_checkers():
    await seed_index()
    service = get_toolbar_service()

    snapshot = await service.inspect("https://coffee.example/guide")
    assert snapshot["status"] == "ok"
    assert snapshot["title"] == "Coffee brewing guide"
    assert snapshot["links"]["inbound"] == 2
    assert snapshot["links"]["internal"] == 1
    assert snapshot["checks"]["has_title"] is True

    missing = await service.inspect("https://nowhere.example/page")
    assert missing["status"] == "not_in_index"

    keyword = await service.check("keyword", {"url": "https://coffee.example/guide", "keyword": "coffee"})
    assert keyword["in_title"] and keyword["in_headings"] and keyword["in_body"]
    assert keyword["occurrences"] >= 2

    backlinks = await service.check("backlink", {"url": "https://coffee.example/guide"})
    assert backlinks["inbound_links"] == 2
    assert backlinks["referring_domains"] == 2
    assert backlinks["dofollow_links"] == 1
    assert backlinks["internal_strength"] is not None

    broken = await service.check("broken-link", {"url": "https://coffee.example/guide"})
    assert broken["broken_count"] == 1
    assert broken["broken_links"][0]["reason"] == "http_404"

    authority = await service.check("authority", {"domain": "coffee.example"})
    assert authority["referring_domains"] == 2

    with pytest.raises(Exception):
        await service.check("spell-check", {"url": "x"})


@pytest.mark.asyncio
async def test_compare_toolbar_with_audit_flags_crawl_time():
    """Acceptance: compare a toolbar result with the same URL in the audit and flag
    differences in crawl time."""
    await seed_index()
    store = get_store()
    user = await store.upsert_user({"id": "user-1", "email": "owner@example.com"})
    project = await store.upsert_project(
        {"id": "project-1", "owner_id": user["id"], "name": "Coffee", "root_url": "https://coffee.example/"}
    )
    crawl = await store.create_project_crawl(
        project_id=project["id"], start_url="https://coffee.example/", status="completed"
    )
    await store.add_audit_result(
        project_crawl_id=crawl["id"],
        project_id=project["id"],
        normalized_url="https://coffee.example/guide",
        http_status=200,
        title="Coffee brewing guide (audit saw newer title)",
        meta_description="How to brew coffee",
        created_at="2027-01-05T10:00:00+00:00",
    )

    service = get_toolbar_service()
    result = await service.compare("user-1", "https://coffee.example/guide")
    assert result["status"] == "ok"
    assert result["comparison"]["audit_found"] is True
    time_check = result["comparison"]["crawl_time"]
    # Toolbar page crawled 2027-01-01, audit row created 2027-01-05: 96 hours apart.
    assert time_check["crawl_times_differ"] is True
    assert time_check["difference_hours"] == 96.0
    fields = {item["field"] for item in result["comparison"]["field_differences"]}
    assert "title" in fields

    # A URL with no audit row reports it honestly.
    none = await service.compare("user-1", "https://coffee.example/broken-target")
    assert none["comparison"]["audit_found"] is False


def test_api_toolbar_and_checkers(client):
    import asyncio

    async def seed():
        store = get_store()
        domain = await store.upsert_domain("coffee.example", url_count=1)
        url_row = await store.upsert_url(
            "https://coffee.example/guide", hostname="coffee.example", scheme="https",
            domain_id=domain["id"], crawl_status="fetched_successfully", inlink_count=0,
        )
        await store.upsert_page(
            url_row["id"], http_status=200, title="Coffee guide", meta_description="brew",
            headings={}, html="<p>best coffee beans</p>", final_url="https://coffee.example/guide",
        )

    asyncio.run(seed())

    inspect = client.get("/api/module-03/toolbar/inspect", params={"url": "https://coffee.example/guide"})
    assert inspect.status_code == 200

    check = client.post(
        "/api/module-03/toolbar/check",
        json={"checker": "keyword", "url": "https://coffee.example/guide", "keyword": "coffee"},
    )
    assert check.status_code == 200
    assert check.json()["in_body"] is True

    compare = client.get("/api/module-03/toolbar/compare", params={"url": "https://coffee.example/guide"})
    assert compare.status_code == 200

    bad = client.post("/api/module-03/toolbar/check", json={"checker": "keyword", "url": "https://x.example/"})
    assert bad.status_code == 400
