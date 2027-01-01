"""Tests for Module 02 AH-M05 Unlinked Mentions & Prospects."""
from __future__ import annotations

import pytest

from modules.module_02_backlinks.unlinked.analysis import (
    find_link_prospects,
    find_unlinked_mentions,
    linked_mentions,
)
from modules.module_02_backlinks.unlinked.repository import reset_unlinked_repository
from modules.module_02_backlinks.unlinked.service import reset_unlinked_service
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_02_unlinked():
    reset_store()
    reset_unlinked_repository()
    reset_unlinked_service()
    yield


def page(url, title="", headings=None, body=""):
    return {
        "url": url,
        "title": title,
        "headings": headings or {},
        "body_text": body,
    }


def link(source, target, anchor="", nofollow=False, seen="2026-12-30T00:00:00+00:00"):
    return {
        "source_url": source,
        "target_url": target,
        "anchor_text": anchor,
        "rel": "nofollow" if nofollow else "",
        "nofollow": nofollow,
        "last_seen_at": seen,
    }


PAGES = [
    page("https://news.example/coffee-story", "Coffee story", {"h1": ["Coffee story"]}, "We love CoffeeCo beans."),
    page("https://blog.example/review", "CoffeeCo review", {}, "A fair CoffeeCo review with details."),
    page("https://coffee.example/home", "CoffeeCo home", {}, "CoffeeCo official site."),
    page("https://other.example/none", "Nothing here", {}, "No brand mentioned."),
]

LINKS = [
    # blog.example already links to the tracked domain, so it is not an unlinked mention
    link("https://blog.example/review", "https://coffee.example/home", anchor="CoffeeCo"),
    # two links from wiki.example to the competitor: dedupe by domain, dofollow wins
    link("https://wiki.example/a", "https://tea.example/", anchor="tea", nofollow=True, seen="2026-12-01T00:00:00+00:00"),
    link("https://wiki.example/b", "https://tea.example/shop", anchor="best tea", seen="2026-12-20T00:00:00+00:00"),
    # the competitor's own site linking itself is not a prospect
    link("https://tea.example/", "https://tea.example/shop", anchor="shop"),
]


def test_brand_search_name_strips_domain():
    from modules.module_02_backlinks.unlinked.analysis import brand_search_name

    assert brand_search_name("HP", "hp.com") == "HP"
    assert brand_search_name("hp.com", "hp.com") == "hp"
    assert brand_search_name("https://www.hp.com", "hp.com") == "hp"


def test_unlinked_mentions_exclude_linked_pages_and_own_domain():
    mentions = find_unlinked_mentions("CoffeeCo", "coffee.example", PAGES, LINKS)
    urls = {item["page_url"] for item in mentions}
    assert urls == {"https://news.example/coffee-story"}
    only = mentions[0]
    assert only["page_domain"] == "news.example"
    assert "body" in only["mention_in"]
    assert "CoffeeCo" in (only["snippet"] or "")


def test_unlinked_mentions_are_case_insensitive():
    mentions = find_unlinked_mentions("coffeeco", "coffee.example", PAGES, LINKS)
    assert {item["page_url"] for item in mentions} == {"https://news.example/coffee-story"}


def test_link_prospects_deduplicate_by_domain_and_prefer_dofollow():
    prospects = find_link_prospects(["tea.example"], PAGES, LINKS)
    assert len(prospects) == 1
    only = prospects[0]
    assert only["source_domain"] == "wiki.example"
    assert only["competitor_domain"] == "tea.example"
    assert only["anchor_text"] == "best tea"
    assert only["nofollow"] is False
    assert only["source_url"] == "https://wiki.example/b"


def test_link_prospects_skip_competitors_own_links():
    prospects = find_link_prospects(["tea.example"], PAGES, LINKS)
    assert all(item["source_domain"] != "tea.example" for item in prospects)


def test_linked_mentions_auto_remove_list():
    stored = [{"page_url": "https://news.example/coffee-story", "status": "open"}]
    now_linked = LINKS + [link("https://news.example/coffee-story", "https://coffee.example/home")]
    assert linked_mentions(stored, now_linked, "coffee.example") == ["https://news.example/coffee-story"]
    assert linked_mentions(stored, LINKS, "coffee.example") == []


async def seed_crawler_fixture():
    store = get_store()

    async def seed(url, hostname, title, body):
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
            http_status=200,
            title=title,
            meta_description=title,
            headings={},
            html=f"<html><body><p>{body}</p></body></html>",
            final_url=url,
        )

    await seed("https://news.example/coffee-story", "news.example", "Coffee story", "We love CoffeeCo beans.")
    await seed("https://coffee.example/home", "coffee.example", "CoffeeCo", "CoffeeCo home page.")
    await store.upsert_link("https://wiki.example/a", "https://tea.example/", anchor_text="tea", nofollow=True)
    await store.upsert_link("https://wiki.example/b", "https://tea.example/shop", anchor_text="best tea")


@pytest.mark.asyncio
async def test_service_run_persists_and_auto_removes():
    from modules.module_02_backlinks.unlinked.service import get_unlinked_service

    await seed_crawler_fixture()
    service = get_unlinked_service()
    report = await service.run("user-1", "CoffeeCo", "coffee.example", ["tea.example"])
    assert report["status"] == "ok"
    assert len(report["mentions"]) == 1
    assert report["mentions"][0]["status"] == "open"
    assert len(report["prospects"]) == 1
    assert report["prospects"][0]["source_domain"] == "wiki.example"
    assert report["summary"]["prospects_deduped_by_domain"] == 1

    # The mention page adds a link to the tracked domain: re-run auto-removes it.
    store = get_store()
    await store.upsert_link("https://news.example/coffee-story", "https://coffee.example/home", anchor_text="CoffeeCo")
    refreshed = await service.run("user-1", "CoffeeCo", "coffee.example", ["tea.example"])
    assert refreshed["auto_linked"] == ["https://news.example/coffee-story"]
    assert refreshed["summary"]["mentions_linked"] == 1
    assert refreshed["summary"]["mentions_open"] == 0

    # Manual status changes persist.
    mention_id = refreshed["mentions"][0]["id"]
    updated = await service.update_mention("user-1", mention_id, "dismissed", None)
    assert updated["status"] == "dismissed"


def test_api_run_import_and_review(client):
    response = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": ["tea.example"]},
    )
    assert response.status_code == 200
    assert response.json()["summary"]["mentions_open"] == 0

    imported = client.post(
        "/api/module-02/unlinked-mentions/import",
        json={
            "source": "authorized_import",
            "rows": [
                {
                    "page_url": "https://news.example/coffee-story",
                    "tracked_domain": "coffee.example",
                    "brand": "CoffeeCo",
                    "page_title": "Coffee story",
                    "snippet": "Mentions CoffeeCo without a link.",
                }
            ],
        },
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 1

    report = client.get("/api/module-02/unlinked-mentions?domain=coffee.example")
    assert report.status_code == 200
    mentions = report.json()["mentions"]
    assert len(mentions) == 1
    assert mentions[0]["source"] == "authorized_import"

    patched = client.patch(
        f"/api/module-02/unlinked-mentions/mentions/{mentions[0]['id']}",
        json={"status": "linked"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "linked"


def test_live_search_stores_unlinked_mention_without_inventing_href(client, mapping_fetcher, monkeypatch):
    mapping_fetcher.pages["https://other.test/coffee-story"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html>
          <head><title>Coffee story</title></head>
          <body><h1>News</h1><p>We love CoffeeCo beans every morning.</p></body>
        </html>
        """,
    }

    async def fake_search(query, *, exclude_domains=None, limit=5):
        if "CoffeeCo" in query:
            return {
                "status": "available",
                "provider": "serpapi",
                "query": query,
                "candidates": ["https://other.test/coffee-story"],
                "organic_count": 1,
                "message": None,
            }
        return {
            "status": "unavailable",
            "provider": "none",
            "query": query,
            "candidates": [],
            "organic_count": 0,
            "message": "No competitor results.",
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.search_external_pages",
        fake_search,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": []},
    ).json()
    assert body["live"]["fetched"] >= 1
    urls = {row["page_url"] for row in body["mentions"]}
    assert any("other.test/coffee-story" in url for url in urls)
    mention = next(row for row in body["mentions"] if "other.test" in row["page_url"])
    assert mention["status"] == "open"
    assert "CoffeeCo" in (mention["snippet"] or mention["page_title"] or "")
    assert mention["source"] == "live_serp"


def test_live_search_skips_page_that_already_links(client, mapping_fetcher, monkeypatch):
    mapping_fetcher.pages["https://other.test/linked-review"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html>
          <head><title>CoffeeCo review</title></head>
          <body>
            <p>CoffeeCo is great.</p>
            <a href="https://coffee.example/">Visit CoffeeCo</a>
          </body>
        </html>
        """,
    }

    async def fake_search(query, *, exclude_domains=None, limit=5):
        return {
            "status": "available",
            "provider": "serpapi",
            "query": query,
            "candidates": ["https://other.test/linked-review"],
            "organic_count": 1,
            "message": None,
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.search_external_pages",
        fake_search,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": []},
    ).json()
    urls = {row["page_url"] for row in body["mentions"]}
    assert not any("linked-review" in url for url in urls)


def test_live_competitor_page_becomes_prospect(client, mapping_fetcher, monkeypatch):
    mapping_fetcher.pages["https://other.test/tea-roundup"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html>
          <head><title>Tea roundup</title></head>
          <body>
            <p>Also try CoffeeCo sometime.</p>
            <a href="https://tea.example/shop">Best tea</a>
          </body>
        </html>
        """,
    }

    async def fake_search(query, *, exclude_domains=None, limit=5):
        if "tea.example" in query:
            return {
                "status": "available",
                "provider": "dataforseo",
                "query": query,
                "candidates": ["https://other.test/tea-roundup"],
                "organic_count": 1,
                "message": None,
            }
        return {
            "status": "unavailable",
            "provider": "none",
            "query": query,
            "candidates": [],
            "organic_count": 0,
            "message": None,
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.search_external_pages",
        fake_search,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": ["tea.example"]},
    ).json()
    assert body["prospects"]
    assert body["prospects"][0]["source_domain"] == "other.test"
    assert body["prospects"][0]["competitor_domain"] == "tea.example"
    assert body["prospects"][0]["anchor_text"] == "Best tea"
    mentions = {row["page_url"] for row in body["mentions"]}
    assert any("tea-roundup" in url for url in mentions)


def test_ahrefs_content_explorer_stores_unlinked_mention(client, mapping_fetcher, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service
    from modules.module_02_backlinks.ahrefs.client import reset_ahrefs_cache

    reset_ahrefs_cache()
    monkeypatch.setenv("AHREFS_API_KEY", "paid-token")
    mapping_fetcher.pages["https://news.example/ahrefs-mention"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html>
          <head><title>Coffee writeup</title></head>
          <body><p>CoffeeCo is mentioned here without a link.</p></body>
        </html>
        """,
    }

    async def fake_get(url, params):
        del params
        if "content-explorer/search" in url:
            return {
                "articles": [
                    {"url": "https://news.example/ahrefs-mention", "title": "Coffee writeup"},
                    {"url": "https://coffee.example/own", "title": "Own page"},
                ]
            }
        if "all-backlinks" in url:
            return {"backlinks": []}
        raise AssertionError(url)

    async def fake_search(query, *, exclude_domains=None, limit=5):
        del query, exclude_domains, limit
        return {
            "status": "unavailable",
            "provider": "none",
            "query": "",
            "candidates": [],
            "organic_count": 0,
            "message": "SERP skipped in test.",
        }

    async def fake_index(domain):
        del domain
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.search_external_pages",
        fake_search,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": []},
    ).json()
    mention = next(row for row in body["mentions"] if "ahrefs-mention" in row["page_url"])
    assert mention["source"] == "ahrefs_api"
    assert mention["status"] == "open"
    assert not any("coffee.example/own" in row["page_url"] for row in body["mentions"])
    assert body["live"]["ahrefs"]["candidates"] == 1


def test_ahrefs_mention_401_does_not_invent_rows(client, mapping_fetcher, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service
    from modules.module_02_backlinks.ahrefs.client import AhrefsApiError, reset_ahrefs_cache

    reset_ahrefs_cache()
    monkeypatch.setenv("AHREFS_API_KEY", "public-only-token")
    mapping_fetcher.pages["https://other.test/serp-mention"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html><head><title>News</title></head>
        <body><p>CoffeeCo beans from a SERP page.</p></body></html>
        """,
    }

    async def fake_get(url, params):
        del params
        raise AhrefsApiError("Ahrefs rejected this key for Site Explorer (401 Unauthorized).", status_code=401)

    async def fake_search(query, *, exclude_domains=None, limit=5):
        del exclude_domains, limit
        if "CoffeeCo" in query:
            return {
                "status": "available",
                "provider": "serpapi",
                "query": query,
                "candidates": ["https://other.test/serp-mention"],
                "organic_count": 1,
                "message": None,
            }
        return {
            "status": "unavailable",
            "provider": "none",
            "query": query,
            "candidates": [],
            "organic_count": 0,
            "message": None,
        }

    async def fake_index(domain):
        del domain
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.search_external_pages",
        fake_search,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_mentions.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": []},
    ).json()
    mention = next(row for row in body["mentions"] if "serp-mention" in row["page_url"])
    assert mention["source"] == "live_serp"
    assert body["live"]["ahrefs"]["status"] == "unavailable"
    assert not any(row.get("source") == "ahrefs_api" for row in body["mentions"])


def test_api_rejects_bad_input(client):
    bad_source = client.post(
        "/api/module-02/unlinked-mentions/import",
        json={"source": "demo", "rows": [{"page_url": "https://x.example/a", "tracked_domain": "coffee.example"}]},
    )
    assert bad_source.status_code == 400
    own_domain = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "CoffeeCo", "domain": "coffee.example", "competitors": ["coffee.example"]},
    )
    assert own_domain.status_code == 400
    invalid_status = client.post(
        "/api/module-02/unlinked-mentions/run",
        json={"brand": "C", "domain": "coffee.example", "competitors": []},
    )
    assert invalid_status.status_code == 422
