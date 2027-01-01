"""Tests for Module 02 AH-I05 Backlink Intelligence & Content Gap."""
from __future__ import annotations

import pytest

from modules.module_02_backlinks.backlink_gap.analysis import (
    classify_links,
    crawl_keyword_gap,
    diff_links,
    linked_domains,
    rank_keyword_gap,
)
from modules.module_02_backlinks.backlink_gap.repository import reset_gap_repository
from modules.module_02_backlinks.backlink_gap.service import reset_gap_service
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_02_gap():
    reset_store()
    reset_gap_repository()
    reset_gap_service()
    yield


def link(source, target, anchor="", nofollow=False):
    return {
        "source_url": source,
        "target_url": target,
        "anchor_text": anchor,
        "rel": "nofollow" if nofollow else "",
        "nofollow": nofollow,
        "last_seen_at": "2026-12-30T00:00:00+00:00",
    }


LINKS = [
    link("https://news.example/story", "https://coffee.example/home", anchor="coffee"),
    link("https://coffee.example/home", "https://tea.example/", anchor="tea"),
    link("https://coffee.example/home", "https://coffee.example/about", anchor="about us"),
    link("https://coffee.example/home", "https://coffee.example/missing-page", anchor="gone"),
    link("https://coffee.example/home", "https://coffee.example/broken", anchor="oops"),
    link("https://coffee.example/home", "https://coffee.example/uncrawled", anchor="not yet"),
]

STATUSES = {
    "https://coffee.example/broken": 500,
}

FAILED_URLS = {
    "https://coffee.example/missing-page",
}


def test_classify_links_scopes_types_and_broken_reasons():
    rows = classify_links("coffee.example", LINKS, STATUSES, FAILED_URLS)
    by_target = {row["target_url"]: row for row in rows}
    assert by_target["https://coffee.example/home"]["scope"] == "inbound"
    assert by_target["https://tea.example"]["scope"] == "outgoing"
    assert by_target["https://coffee.example/about"]["scope"] == "internal"
    assert all(row["link_type"] == "dofollow" for row in rows)
    broken = by_target["https://coffee.example/broken"]
    assert broken["scope"] == "internal"
    assert "error_status" in broken["broken_reasons"]
    missing = by_target["https://coffee.example/missing-page"]
    assert "target_failed" in missing["broken_reasons"]
    # A never-attempted internal target is not evidence of a broken link.
    assert by_target["https://coffee.example/uncrawled"]["broken_reasons"] == []


def test_classify_links_marks_nofollow():
    rows = classify_links("coffee.example", [link("https://a.example/x", "https://coffee.example/", nofollow=True)], {}, set())
    assert rows[0]["link_type"] == "nofollow"


def test_diff_links_detects_new_and_lost():
    previous = [link("https://a.example/1", "https://coffee.example/"), link("https://b.example/2", "https://coffee.example/")]
    current = [link("https://b.example/2", "https://coffee.example/"), link("https://c.example/3", "https://coffee.example/")]
    new_keys, lost_keys = diff_links(previous, current)
    assert new_keys == {("https://c.example/3", "https://coffee.example")}
    assert lost_keys == {("https://a.example/1", "https://coffee.example")}


def test_linked_domains_counts():
    domains = linked_domains(classify_links("coffee.example", LINKS, STATUSES, FAILED_URLS))
    assert domains["outgoing"][0]["domain"] == "tea.example"
    assert domains["outgoing"][0]["links"] == 1
    assert domains["inbound"] == [{"domain": "news.example", "links": 1}]


def page(url, title, headings=None, body=""):
    return {"url": url, "title": title, "headings": headings or {}, "body_text": body}


def test_crawl_keyword_gap_per_competitor_rows():
    pages = [
        page("https://coffee.example/home", "CoffeeCo home", {"h1": ["Fresh coffee beans"]}),
        page("https://tea.example/guide", "Tea brewing guide", {"h1": ["Tea brewing guide"]}),
        page("https://tea.example/other", "Tea gifts", {"h1": ["Tea gift baskets"]}),
        page("https://juice.example/main", "Cold brew tea recipes", {"h1": ["Cold brew tea recipes"]}),
    ]
    gaps = crawl_keyword_gap("coffee.example", ["tea.example", "juice.example"], pages)
    tea_keywords = set(gaps["tea.example"])
    # "cold brew tea recipes" is shared with juice.example but rows are per competitor.
    assert "brewing guide" in tea_keywords or "tea brewing guide" in tea_keywords
    juice_keywords = set(gaps["juice.example"])
    assert any("cold brew" in keyword for keyword in juice_keywords)
    # Phrases already on the tracked domain's pages never appear.
    mine = set(crawl_keyword_gap("coffee.example", [], pages).keys())
    assert not mine
    assert not any("fresh coffee beans" in keyword for keyword in list(tea_keywords) + list(juice_keywords))


def test_rank_keyword_gap_skips_tracked_keywords():
    tracked_rows = [{"keyword": "espresso beans", "domain": "coffee.example"}]
    competitor_rows = [
        {"keyword": "espresso beans", "domain": "tea.example"},  # tracked has it: not a gap
        {"keyword": "green tea", "domain": "tea.example"},
    ]
    gaps = rank_keyword_gap("coffee.example", competitor_rows, tracked_rows)
    assert set(gaps["tea.example"]) == {"green tea"}


async def seed_crawler():
    store = get_store()

    async def seed(url, hostname, title, html, status=200):
        domain = await store.upsert_domain(hostname, url_count=1)
        url_row = await store.upsert_url(
            url,
            hostname=hostname,
            scheme="https",
            domain_id=domain["id"],
            crawl_status="fetched_successfully",
            inlink_count=0,
        )
        await store.upsert_page(
            url_row["id"],
            http_status=status,
            title=title,
            meta_description=title,
            headings={},
            html=html,
            final_url=url,
        )

    await seed("https://coffee.example/home", "coffee.example", "CoffeeCo home", "<html><body><p>CoffeeCo home page</p></body></html>")
    await seed("https://coffee.example/broken", "coffee.example", "Broken page", "<html><body><p>oops</p></body></html>", status=500)
    await seed("https://tea.example/guide", "tea.example", "Tea brewing guide", "<html><body><h1>Tea brewing guide</h1><p>All about tea brewing</p></body></html>")
    await store.upsert_link("https://news.example/story", "https://coffee.example/home", anchor_text="coffee")
    await store.upsert_link("https://coffee.example/home", "https://tea.example/", anchor_text="tea")
    await store.upsert_link("https://coffee.example/home", "https://coffee.example/broken", anchor_text="oops")


@pytest.mark.asyncio
async def test_removed_link_appears_as_lost_after_recheck():
    from modules.module_02_backlinks.backlink_gap.service import get_gap_service

    await seed_crawler()
    service = get_gap_service()
    first = await service.recheck("user-1", "coffee.example", ["tea.example"])
    assert first["summary"]["new"] >= 2  # healthy links are new on the first recheck
    lost_before = {row["target_url"] for row in first["groups"]["lost"]}
    assert "https://tea.example" not in lost_before

    # The outgoing link to tea.example disappears from the crawl store.
    store = get_store()
    store.links.pop(("https://coffee.example/home", "https://tea.example/"), None)

    second = await service.recheck("user-1", "coffee.example", ["tea.example"])
    lost_targets = {row["target_url"] for row in second["groups"]["lost"]}
    assert "https://tea.example" in lost_targets
    assert second["summary"]["lost"] >= 1
    assert len(second["history"]) == 2


@pytest.mark.asyncio
async def test_broken_link_and_content_gap_report():
    from modules.module_02_backlinks.backlink_gap.service import get_gap_service

    await seed_crawler()
    service = get_gap_service()
    report = await service.recheck("user-1", "coffee.example", ["tea.example"])
    broken_targets = {row["target_url"]: row for row in report["groups"]["broken"]}
    assert "https://coffee.example/broken" in broken_targets
    assert "error_status" in broken_targets["https://coffee.example/broken"]["broken_reasons"]

    gap_keywords = {(gap["competitor_domain"], gap["keyword"]) for gap in report["gaps"]}
    assert ("tea.example", "brewing guide") in gap_keywords or ("tea.example", "tea brewing guide") in gap_keywords

    gap_id = report["gaps"][0]["id"]
    updated = await service.update_gap("user-1", gap_id, "dismissed", None)
    assert updated["status"] == "dismissed"


def test_api_recheck_and_review(client):
    first = client.post(
        "/api/module-02/backlink-gap/recheck",
        json={"domain": "coffee.example", "competitors": ["tea.example"]},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["status"] == "ok"
    assert body["harvest"]["harvested"] is False

    report = client.get("/api/module-02/backlink-gap", params={"domain": "coffee.example"})
    assert report.status_code == 200

    own_domain = client.post(
        "/api/module-02/backlink-gap/recheck",
        json={"domain": "coffee.example", "competitors": ["coffee.example"]},
    )
    assert own_domain.status_code == 400

    bad_status = client.patch(
        "/api/module-02/backlink-gap/gaps/00000000-0000-0000-0000-000000000000",
        json={"status": "archived"},
    )
    assert bad_status.status_code == 400


def test_recheck_crawls_mapped_site(client, mapping_fetcher):
    first = client.post(
        "/api/module-02/backlink-gap/recheck",
        json={"domain": "example.com", "competitors": ["other.test"]},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["harvest"]["harvested"] is True
    assert body["harvest"]["pages_indexed"] >= 1
    live = int(body["scopes"]["internal"] or 0) + int(body["scopes"]["outgoing"] or 0)
    assert live >= 1
