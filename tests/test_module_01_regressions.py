"""Regression tests for Module 01 development audit fixes."""
from __future__ import annotations

import csv
import io

import pytest

from modules.module_01_keyword_research.cannibalization.analysis import detect_cannibalization
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import plain_crawl_message
from modules.module_01_keyword_research.keywords_explorer import keyword_suggestions
from modules.module_01_keyword_research.keywords_explorer.repository import (
    get_keyword_repository,
    reset_keyword_repository,
)
from modules.module_01_keyword_research.keywords_explorer.service import reset_keywords_explorer_service
from modules.module_01_keyword_research.keywords_explorer.text_utils import phrase_matches, url_matches_domain
from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import (
    _page_relevance,
    calculate_personal_kd,
)
from modules.module_01_keyword_research.shared_services.repository import (
    get_module_repository,
    reset_module_repository,
)
from modules.module_01_keyword_research.shared_services.service import (
    get_keyword_research_service,
    reset_keyword_research_service,
)
from shared.crawler.store import reset_store


@pytest.fixture(autouse=True)
def isolated_regressions():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_module_repository()
    reset_keyword_research_service()
    yield


def auth_header(client, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post("/api/module-01/session", json={"email": email})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_list_detail_and_csv_export_include_metrics_and_escape_fields(client):
    headers = auth_header(client)
    saved = client.post("/api/module-01/keywords", json={"keyword": 'coffee, "beans"'}).json()
    keyword_id = saved["id"]
    repo = get_keyword_repository()
    repo.metrics[keyword_id] = {"keyword_id": keyword_id, "difficulty": 42.5, "search_volume": 320, "cpc": 1.4}
    repo.intents[keyword_id] = {"keyword_id": keyword_id, "intent": "commercial"}
    created = client.post("/api/module-01/lists", json={"name": "Core, list"}, headers=headers).json()
    client.post(
        f"/api/module-01/lists/{created['id']}/items",
        json={"keyword_id": keyword_id},
        headers=headers,
    )

    detail = client.get(f"/api/module-01/lists/{created['id']}", headers=headers).json()
    item = detail["items"][0]
    assert item["difficulty"] == 42.5
    assert item["intent"] == "commercial"
    assert item["search_volume"] == 320

    exported = client.get(f"/api/module-01/lists/{created['id']}/export", headers=headers).json()
    rows = list(csv.reader(io.StringIO(exported["csv"])))
    assert rows[0] == ["keyword", "normalized_keyword", "market", "language", "difficulty", "intent"]
    assert len(rows[1]) == 6
    assert rows[1][0] == 'coffee, "beans"'
    assert rows[1][4] == "42.5"
    assert rows[1][5] == "commercial"


def test_magic_tool_numeric_sort_numeric_and_missing_last(client):
    repo = get_keyword_repository()
    for keyword, volume in [("coffee a", 20), ("coffee b", 100), ("coffee c", 3), ("coffee missing", None)]:
        saved = client.post("/api/module-01/keywords", json={"keyword": keyword}).json()
        repo.metrics[saved["id"]] = {"keyword_id": saved["id"], "search_volume": volume, "difficulty": 10}

    desc = client.get("/api/module-01/magic-tool", params={"q": "coffee", "sort": "-search_volume"}).json()
    assert [item["search_volume"] for item in desc["items"]] == [100, 20, 3, None, None]
    assert {item["keyword"] for item in desc["items"]} == {"coffee a", "coffee b", "coffee c", "coffee missing", "coffee"}

    asc = client.get("/api/module-01/magic-tool", params={"q": "coffee", "sort": "search_volume"}).json()
    assert [item["search_volume"] for item in asc["items"]] == [3, 20, 100, None, None]


def test_domain_matching_rejects_lookalike_hosts():
    assert url_matches_domain("https://coffee.example/a", "coffee.example")
    assert url_matches_domain("https://www.coffee.example/a", "coffee.example")
    assert not url_matches_domain("https://notcoffee.example/a", "coffee.example")
    assert not url_matches_domain("https://coffee.example.other.test/a", "coffee.example")
    assert not url_matches_domain("https://other.test/coffee.example", "coffee.example")


def test_personal_kd_ignores_lookalike_domains_and_links():
    lookalike = {
        "hostname": "notcoffee.example",
        "url": "https://notcoffee.example/a",
        "title": "Coffee beans guide",
        "headings": {"h1": ["Coffee beans"]},
        "body_text": "coffee beans",
    }
    result = calculate_personal_kd(
        "coffee.example",
        "coffee beans",
        [lookalike],
        [
            {
                "source_url": "https://notcoffee.example/a",
                "target_url": "https://notcoffee.example/b",
            }
        ],
    )
    assert result["factors"]["content_relevance"]["status"] == "unavailable"
    assert result["factors"]["topical_relevance"]["status"] == "unavailable"
    assert result["factors"]["internal_linking"]["status"] == "unavailable"

    own = {**lookalike, "hostname": "coffee.example", "url": "https://coffee.example/a"}
    own_result = calculate_personal_kd(
        "coffee.example",
        "coffee beans",
        [own],
        [
            {
                "source_url": "https://coffee.example/a",
                "target_url": "https://www.coffee.example/b",
            },
            {
                "source_url": "https://notcoffee.example/a",
                "target_url": "https://coffee.example/b",
            },
        ],
    )
    assert own_result["factors"]["content_relevance"]["value"] == 100.0
    assert own_result["factors"]["internal_linking"]["value"] == 8.0


def test_cannibalization_ignores_lookalike_domain_pages():
    def page(page_id: str, host: str) -> dict:
        return {
            "page_id": page_id,
            "hostname": host,
            "url": f"https://{host}/{page_id}",
            "title": "Coffee Beans Guide",
            "body_text": "coffee beans coffee beans guide",
            "html": "<h1>Coffee Beans Guide</h1><p>coffee beans coffee beans guide</p>",
            "headings": {"h1": ["Coffee Beans Guide"]},
        }

    assert detect_cannibalization("coffee.example", [page("a", "notcoffee.example"), page("b", "notcoffee.example")]) == []
    cases = detect_cannibalization("coffee.example", [page("a", "coffee.example"), page("b", "www.coffee.example")])
    assert cases
    assert {url["url"] for url in cases[0]["urls"]} == {
        "https://coffee.example/a",
        "https://www.coffee.example/b",
    }


def test_cannibalization_ignores_shared_brand_titles_and_footer_headings():
    def page(slug: str, title: str, h1: str) -> dict:
        return {
            "page_id": slug,
            "hostname": "docs.example",
            "url": f"https://docs.example/{slug}",
            "title": f"{title} - Example Docs",
            "body_text": f"{h1} unique {slug} content for this section.",
            "html": f"<h1>{h1}</h1><h4>Terms and policies</h4><h4>Social</h4>",
            "headings": {"h1": [h1], "h4": ["Terms and policies", "Social"]},
        }

    pages = [
        page("tools", "Tools", "Tools"),
        page("learn", "Getting started", "Getting started"),
        page("governance", "Governance", "Governance"),
        page("community", "Community", "Community"),
        page("funding", "Funding", "Funding"),
        page("install", "Install", "Install"),
    ]
    cases = detect_cannibalization("docs.example", pages)
    keywords = {case["keyword"] for case in cases}
    assert "terms and policies" not in keywords
    assert "social" not in keywords
    assert "example docs" not in keywords
    assert cases == []


def test_cannibalization_still_detects_near_duplicate_topic_pages():
    pages = [
        {
            "page_id": "beans",
            "hostname": "coffee.example",
            "url": "https://coffee.example/beans",
            "title": "Best Coffee Beans Guide",
            "body_text": "Buy arabica coffee beans for espresso at home.",
            "html": "<h1>Best Coffee Beans</h1>",
            "headings": {"h1": ["Best Coffee Beans"], "h2": ["Arabica coffee beans"]},
        },
        {
            "page_id": "best-beans",
            "hostname": "coffee.example",
            "url": "https://coffee.example/best-beans",
            "title": "Best Coffee Beans Review",
            "body_text": "Compare the best coffee beans for home espresso.",
            "html": "<h1>Best Coffee Beans Review</h1>",
            "headings": {"h1": ["Best Coffee Beans Review"], "h2": ["Coffee beans comparison"]},
        },
        {
            "page_id": "careers",
            "hostname": "coffee.example",
            "url": "https://coffee.example/careers",
            "title": "Careers and Office Hours",
            "body_text": "Join the team. Warehouse note about shipping.",
            "html": "<h1>Join the team</h1>",
            "headings": {"h1": ["Join the team"], "h2": ["Office hours"]},
        },
    ]
    cases = detect_cannibalization("coffee.example", pages)
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "https://coffee.example/beans" in competing
    assert "https://coffee.example/best-beans" in competing
    assert "https://coffee.example/careers" not in competing


@pytest.mark.asyncio
async def test_cannibalization_attaches_www_rank_and_lists_canonical_domain(client):
    from tests.test_module_01_verification import seed_page

    headers = auth_header(client)
    await seed_page(
        "https://coffee.example/beans",
        "coffee.example",
        "Best Coffee Beans Guide",
        "<html><body><h1>Best Coffee Beans</h1><p>Buy arabica coffee beans for espresso.</p></body></html>",
        {"h1": ["Best Coffee Beans"], "h2": ["Arabica coffee beans"]},
    )
    await seed_page(
        "https://coffee.example/best-beans",
        "coffee.example",
        "Best Coffee Beans Review",
        "<html><body><h1>Best Coffee Beans Review</h1><p>Compare the best coffee beans for home espresso.</p></body></html>",
        {"h1": ["Best Coffee Beans Review"], "h2": ["Coffee beans comparison"]},
    )
    first = client.post("/api/module-01/cannibalization/run", json={"domain": "www.coffee.example"}, headers=headers)
    assert first.status_code == 200
    assert first.json()["domain"] == "coffee.example"
    assert first.json()["count"] >= 1
    keyword = first.json()["cases"][0]["keyword"]
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "www.coffee.example", "name": "Coffee", "device": "desktop", "country": "US"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    added = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": keyword},
        headers=headers,
    )
    assert added.status_code == 200
    imported = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={
            "source": "authorized_import",
            "rows": [{"keyword": keyword, "position": 4, "ranking_url": "https://www.coffee.example/beans"}],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    rerun = client.post("/api/module-01/cannibalization/run", json={"domain": "coffee.example"}, headers=headers)
    assert rerun.status_code == 200
    ranked = [
        url
        for case in rerun.json()["cases"]
        for url in case["competing_urls"]
        if url["url"] == "https://coffee.example/beans"
    ]
    assert ranked
    assert ranked[0]["ranking_position"] == 4
    listed = client.get("/api/module-01/cannibalization", params={"domain": "www.coffee.example"}, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] >= 1


def test_cannibalization_ignores_brand_token_title_overlap():
    def page(slug: str, title: str, h1: str, extra_h2: str) -> dict:
        return {
            "page_id": slug,
            "hostname": "brand.example",
            "url": f"https://brand.example/{slug}",
            "title": f"{title} - Brand",
            "body_text": f"{h1} unique {slug} copy.",
            "html": f"<h1>{h1}</h1><h2>{extra_h2}</h2>",
            "headings": {"h1": [h1], "h2": [extra_h2, "Why Brand is the best place to shop"]},
        }

    pages = [
        page("watch", "Brand Watch", "Brand Watch", "Explore the lineup"),
        page("homeview", "Brand HomeView", "Welcome, Brand HomeView", "Meet HomeView"),
        page("phone", "Phone", "Phone", "Explore the lineup"),
        page("tablet", "Tablet", "Tablet", "Explore the lineup"),
        page("laptop", "Laptop", "Laptop", "Explore the lineup"),
    ]
    cases = detect_cannibalization("brand.example", pages)
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "https://brand.example/watch" not in competing
    assert "https://brand.example/homeview" not in competing
    assert cases == []


def test_cannibalization_detects_identical_locale_titles():
    def page(path: str) -> dict:
        return {
            "page_id": path,
            "hostname": "brand.example",
            "url": f"https://brand.example/{path}/",
            "title": "Internet for people, not profit",
            "body_text": "Welcome to Brand. Internet for people, not profit.",
            "html": "<h1>Welcome to Brand</h1>",
            "headings": {"h1": ["Welcome to Brand"]},
        }

    pages = [
        page("en-US"),
        page("ach"),
        page("br"),
        {
            "page_id": "about",
            "hostname": "brand.example",
            "url": "https://brand.example/about/",
            "title": "Learn about Brand",
            "body_text": "Company history.",
            "html": "<h1>Guard the open internet</h1>",
            "headings": {"h1": ["Guard the open internet"]},
        },
        {
            "page_id": "privacy",
            "hostname": "brand.example",
            "url": "https://brand.example/privacy/",
            "title": "Cookie settings",
            "body_text": "Manage cookies.",
            "html": "<h1>Cookie settings</h1>",
            "headings": {"h1": ["Cookie settings"]},
        },
        {
            "page_id": "vpn",
            "hostname": "brand.example",
            "url": "https://brand.example/vpn/",
            "title": "Private browsing VPN",
            "body_text": "Encrypt traffic on public wifi.",
            "html": "<h1>Private browsing VPN</h1>",
            "headings": {"h1": ["Private browsing VPN"]},
        },
    ]
    cases = detect_cannibalization("brand.example", pages)
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "https://brand.example/en-US/" in competing
    assert "https://brand.example/ach/" in competing
    assert "https://brand.example/br/" in competing
    assert "https://brand.example/about/" not in competing
    identical = [
        case
        for case in cases
        if {item["url"] for item in case["urls"]}
        >= {"https://brand.example/en-US/", "https://brand.example/ach/", "https://brand.example/br/"}
    ]
    assert identical


def test_cannibalization_ignores_repeated_storefront_title_templates():
    def page(slug: str, title: str, h1: str = "") -> dict:
        headings = {"h1": [h1]} if h1 else {}
        return {
            "page_id": slug,
            "hostname": "mi.example",
            "url": f"https://mi.example/us/{slug}",
            "title": title,
            "body_text": f"{title} unique {slug} copy.",
            "html": f"<h1>{h1 or title}</h1>",
            "headings": headings,
        }

    pages = [
        page("", "Xiaomi United States | Xiaomi Official Website", "Xiaomi United States | Xiaomi Official Website"),
        page("support", "Xiaomi United States"),
        page("smart-home", "Xiaomi United States"),
        page("wearables", "Xiaomi United States"),
        page("life-style", "Xiaomi United States"),
        page("product-list/tv-media", "TVs & Media, Xiaomi United States Online"),
        page("product-list/environment-appliance", "Environment Appliance, Xiaomi United States Online"),
        page("product/xiaomi-sound-outdoor", "Xiaomi Sound Outdoor | Xiaomi United States | All Specs, Features", "Xiaomi Sound Outdoor Overview"),
        page("product/xiaomi-sound-pocket", "Xiaomi Sound Pocket | Xiaomi United States | All Specs, Features", "Xiaomi Sound Pocket Overview"),
        page("product/xiaomi-tv-stick-4k", "Xiaomi TV Stick 4K | Xiaomi United States | All Specs, Features", "Xiaomi TV Stick 4K Overview"),
        page("sitemap", "Sitemap - Mi Xiaomi United States", "Sitemap"),
        page("select-location", "Select Location - Mi Xiaomi United States"),
    ]
    cases = detect_cannibalization("mi.example", pages)
    keywords = {case["keyword"] for case in cases}
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "united states" not in keywords
    assert "states all specs" not in keywords
    assert "united states online" not in keywords
    assert "https://mi.example/us/product/xiaomi-sound-outdoor" not in competing
    assert "https://mi.example/us/product-list/tv-media" not in competing
    assert "https://mi.example/us/support" not in competing
    assert cases == []


def test_cannibalization_ignores_docs_template_titles():
    def page(slug: str, title: str, h1: str) -> dict:
        return {
            "page_id": slug,
            "hostname": "docs.example",
            "url": f"https://docs.example/{slug}",
            "title": f"{title} — Python 3.15.3 documentation",
            "body_text": f"{h1} unique {slug} documentation body.",
            "html": f"<h1>{h1}</h1>",
            "headings": {"h1": [h1], "h2": ["Navigation", "This page"]},
        }

    pages = [
        page("tutorial", "The Python Tutorial", "The Python Tutorial"),
        page("library", "The Python standard library", "The Python standard library"),
        page("reference", "The Python Language Reference", "The Python Language Reference"),
        page("faq", "Python Frequently Asked Questions", "Python Frequently Asked Questions"),
        page("howto", "Topic guides", "Topic guides"),
        page("installing", "Installing Python modules", "Installing Python modules"),
    ]
    cases = detect_cannibalization("docs.example", pages)
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "https://docs.example/tutorial" not in competing
    assert "https://docs.example/library" not in competing
    assert "https://docs.example/reference" not in competing
    assert cases == []


@pytest.mark.asyncio
async def test_funnel_reports_sort_out_of_order_events_chronologically(client):
    headers = auth_header(client)
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Coffee", "domain": "coffee.example"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/funnels",
        json={"name": "Signup", "steps": ["/", "/pricing", "/signup"]},
        headers=headers,
    )
    descending = [
        {"session_id": "s1", "page_url": "/signup", "occurred_at": "2026-12-03T10:00:03+00:00"},
        {"session_id": "s1", "page_url": "/pricing", "occurred_at": "2026-12-03T10:00:02+00:00"},
        {"session_id": "s1", "page_url": "/", "occurred_at": "2026-12-03T10:00:01+00:00"},
    ]
    funnels = await get_keyword_research_service().funnel_reports(site["id"], descending)
    assert [step["sessions"] for step in funnels[0]["steps"]] == [1, 1, 1]
    assert await get_module_repository().list_funnels(site["id"])


def test_phrase_matching_respects_token_boundaries_in_personal_kd():
    assert phrase_matches("car", "Car rental guide")
    assert phrase_matches("coffee beans", "Best Coffee, Beans and more")
    assert not phrase_matches("car", "Career guide")
    assert not phrase_matches("car", "Careers")
    assert not phrase_matches("", "anything")

    career_page = {
        "hostname": "coffee.example",
        "url": "https://coffee.example/careers",
        "title": "Career guide",
        "headings": {"h1": ["Careers at Coffee"]},
        "body_text": "career opportunities",
    }
    assert _page_relevance("car", career_page) == 0.0
    result = calculate_personal_kd("coffee.example", "car", [career_page], [])
    assert result["factors"]["content_relevance"]["value"] == 0.0
    assert result["factors"]["title_heading_relevance"]["value"] == 0.0

    car_page = {**career_page, "title": "Car rental guide", "headings": {"h1": ["Car rental"]}}
    assert _page_relevance("car", car_page) == 100.0
    car_result = calculate_personal_kd("coffee.example", "car", [car_page], [])
    assert car_result["factors"]["title_heading_relevance"]["value"] == 100.0


def test_suggestion_relevance_normalizes_by_max_occurrence(monkeypatch):
    captured = []

    def fake_relevance(seed, candidate, **kwargs):
        captured.append((candidate, kwargs["term_frequency"], kwargs["max_frequency"]))
        return 1.0

    monkeypatch.setattr(keyword_suggestions, "suggestion_relevance", fake_relevance)
    pages = [
        {
            "page_id": "p1",
            "title": "coffee beans coffee beans coffee beans",
            "body_text": "coffee beans coffee beans coffee beans",
            "headings": {},
        }
    ]
    suggestions = keyword_suggestions.generate_suggestions("coffee", pages, limit=20)
    assert suggestions
    max_seen = max(item[2] for item in captured)
    assert max_seen > 1
    assert all(max_frequency == max_seen for _, _, max_frequency in captured)
    assert all(term_frequency <= max_frequency for _, term_frequency, max_frequency in captured)


def test_map_detail_prefers_explicit_import_over_creation_baseline(client):
    headers = auth_header(client)
    created = client.post(
        "/api/module-01/map-rank/projects",
        json={
            "keyword": "coffee shop",
            "keywords": ["espresso near me"],
            "latitude": 40.7128,
            "longitude": -74.006,
            "radius_km": 3,
            "grid_size": 3,
            "domain": "map.example",
        },
        headers=headers,
    ).json()
    imported = client.post(
        f"/api/module-01/map-rank/projects/{created['id']}/import",
        json={
            "source": "authorized_maps_export",
            "rows": [
                {
                    "row_index": 1,
                    "col_index": 1,
                    "keyword": "coffee shop",
                    "position": 4,
                    "tracked_at": "2026-01-15T10:00:00+00:00",
                }
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200

    detail = client.get(f"/api/module-01/map-rank/projects/{created['id']}", headers=headers).json()
    center = next(cell for cell in detail["cells"] if cell["row_index"] == 1 and cell["col_index"] == 1)
    assert center["position"] == 4
    assert center["position_status"] == "ranked"
    assert center["source"] == "authorized_maps_export"
    baseline = next(cell for cell in detail["cells"] if cell["row_index"] == 0 and cell["col_index"] == 0)
    assert baseline["position"] is None
    assert baseline["position_status"] == "unavailable"

    dated = client.get(
        f"/api/module-01/map-rank/projects/{created['id']}",
        params={"keyword": "coffee shop", "tracked_on": "2026-01-15"},
        headers=headers,
    ).json()
    dated_center = next(cell for cell in dated["cells"] if cell["row_index"] == 1 and cell["col_index"] == 1)
    assert dated_center["position"] == 4

    comparison = client.get(
        f"/api/module-01/map-rank/projects/{created['id']}/compare",
        params={"date_a": "2026-01-15", "date_b": "2026-01-16", "keyword": "coffee shop"},
        headers=headers,
    ).json()
    compared_center = next(cell for cell in comparison["cells"] if cell["row_index"] == 1 and cell["col_index"] == 1)
    assert compared_center["position_a"] == 4
    assert compared_center["position_b"] is None


def test_map_check_without_key_keeps_ranks_unavailable(client):
    headers = auth_header(client)
    created = client.post(
        "/api/module-01/map-rank/projects",
        json={
            "keyword": "pizza",
            "latitude": 40.7455096,
            "longitude": -74.0083012,
            "radius_km": 2,
            "grid_size": 3,
            "domain": "littleitalypizza.com",
        },
        headers=headers,
    ).json()
    checked = client.post(
        f"/api/module-01/map-rank/projects/{created['id']}/check",
        json={"keyword": "pizza"},
        headers=headers,
    )
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["checked"] == 0
    assert all(cell["position"] is None for cell in payload["cells"])
    assert all(cell["position_status"] == "unavailable" for cell in payload["cells"])
    assert "not invented" in payload["message"]


def test_map_check_stores_serpapi_google_maps_positions(client, monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "test-key")
    monkeypatch.setenv("SERP_PROVIDER", "serpapi")

    async def fake_maps(q, *, latitude, longitude, zoom="15.1z"):
        assert q == "pizza"
        assert zoom == "15.1z"
        return {
            "status": "available",
            "provider": "serpapi",
            "local_results": [
                {
                    "position": 1,
                    "title": "Joe's Pizza Broadway",
                    "website": "http://joespizzanyc.com/",
                    "domain": "joespizzanyc.com",
                },
                {
                    "position": 2,
                    "title": "Little Italy Pizza",
                    "website": "https://www.littleitalypizza.com/",
                    "domain": "www.littleitalypizza.com",
                },
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_maps",
        fake_maps,
    )
    headers = auth_header(client)
    created = client.post(
        "/api/module-01/map-rank/projects",
        json={
            "keyword": "pizza",
            "latitude": 40.7455096,
            "longitude": -74.0083012,
            "radius_km": 2,
            "grid_size": 3,
            "domain": "littleitalypizza.com",
            "business_name": "Little Italy Pizza",
        },
        headers=headers,
    ).json()
    checked = client.post(
        f"/api/module-01/map-rank/projects/{created['id']}/check",
        json={"keyword": "pizza"},
        headers=headers,
    )
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["checked"] == 9
    assert payload["ranked_cells"] == 9
    assert all(cell["position"] == 2 for cell in payload["cells"])
    assert all(cell["source"] == "serpapi_google_maps" for cell in payload["cells"])
    assert "Found a rank in 9 cells" in payload["message"]


@pytest.mark.asyncio
async def test_memory_replace_cannibal_urls_removes_stale_rows():
    repo = get_module_repository()
    case = await repo.upsert_cannibal_case(
        user_id="u1",
        domain="coffee.example",
        keyword="coffee beans",
        normalized_keyword="coffee beans",
        similarity=0.5,
        severity="medium",
        evidence={"reason": "fixture"},
    )
    await repo.replace_cannibal_urls(
        case["id"],
        [
            {"url": "https://coffee.example/a", "title": "A", "ranking_status": "unavailable"},
            {"url": "https://coffee.example/b", "title": "B", "ranking_status": "unavailable"},
        ],
    )
    await repo.replace_cannibal_urls(
        case["id"],
        [{"url": "https://coffee.example/b", "title": "B updated", "ranking_status": "unavailable"}],
    )
    urls = await repo.list_cannibal_urls(case["id"])
    assert [item["url"] for item in urls] == ["https://coffee.example/b"]
    assert urls[0]["title"] == "B updated"


def test_intent_uses_keyword_not_page_cta_language():
    from modules.module_01_keyword_research.keywords_explorer.search_intent import classify_intent

    result = classify_intent("mobile phones", ["Buy cheap laptops and shop deals today"])
    assert result["intent"] == "informational"


def test_generic_unigrams_are_not_extracted():
    from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import extract_from_page

    extracted = extract_from_page(
        {
            "title": "Mobile phones",
            "meta_description": "All mobile phones",
            "headings": {"h1": ["Mobile phones"]},
            "body_text": "Support home more best download information",
            "body_tokens": ["support", "home", "more", "best", "download", "information", "mobile", "phones"],
        }
    )
    names = {item["normalized_keyword"] for item in extracted}
    assert "mobile phones" in names
    assert "support" not in names
    assert "home" not in names
    assert "what" not in names


def test_check_placeholder_does_not_hide_imported_rank(client):
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example"},
        headers=headers,
    ).json()["id"]
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 3}]},
        headers=headers,
    )
    client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers).json()
    assert reports["current_ranking_report"][0]["position"] == 3


def test_list_import_and_duplicate_analytics_event(client):
    headers = auth_header(client)
    created = client.post("/api/module-01/lists", json={"name": "Imported"}, headers=headers).json()
    imported = client.post(
        f"/api/module-01/lists/{created['id']}/import",
        json={"csv": "keyword\narabica coffee\ncoffee beans\n"},
        headers=headers,
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 2
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Coffee", "domain": "coffee.example"},
        headers=headers,
    ).json()
    payload = {
        "event_name": "page_view",
        "visitor_id": "v1",
        "session_id": "s-dup",
        "page_url": "/",
        "occurred_at": "2026-12-01T10:00:00+00:00",
    }
    first = client.post(f"/api/module-01/analytics/sites/{site['id']}/collect", json=payload)
    second = client.post(f"/api/module-01/analytics/sites/{site['id']}/collect", json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["page_views"] == 1
    assert dashboard["landing_pages"]["/"] == 1


def test_personal_kd_exposes_topical_authority_and_site_inputs():
    from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd

    pages = [
        {
            "hostname": "coffee.example",
            "url": "https://coffee.example/guide",
            "title": "Coffee beans guide",
            "headings": {"h1": ["Coffee beans guide"]},
            "body_text": "Coffee beans and espresso beans.",
        }
    ]
    links = [
        {
            "source_url": "https://coffee.example/guide",
            "target_url": "https://coffee.example/beans",
        },
        {
            "source_url": "https://other.example/link",
            "target_url": "https://coffee.example/guide",
        },
    ]
    result = calculate_personal_kd("coffee.example", "coffee beans", pages, links, ranking_position=3)
    assert result["general_kd"] is not None
    assert result["personal_kd"] is not None
    assert result["topical_authority"]["status"] == "measured"
    assert 0 <= result["topical_authority"]["score"] <= 100
    assert result["site_inputs"]["indexed_domain_pages"] == 1
    assert result["site_inputs"]["matched_keyword_tokens"] == 2
    assert result["site_inputs"]["internal_links"] == 1
    assert result["site_inputs"]["referring_domains"] == 1
    assert result["site_inputs"]["latest_rank_position"] == 3
    assert "topical_relevance" in result["topical_authority"]["inputs"]

    empty = calculate_personal_kd("empty.example", "coffee beans", [], [], ranking_position=None)
    assert empty["topical_authority"]["status"] == "unavailable"
    assert empty["topical_authority"]["score"] is None
    assert empty["site_inputs"]["indexed_domain_pages"] == 0

    leftover_links = calculate_personal_kd(
        "empty.example",
        "coffee beans",
        [],
        [{"source_url": "https://other.example/a", "target_url": "https://other.example/b"}],
        ranking_position=None,
    )
    assert leftover_links["factors"]["backlink_strength"]["status"] == "unavailable"
    assert leftover_links["topical_authority"]["status"] == "unavailable"
    assert leftover_links["factors"]["topical_relevance"]["value"] is None

    unranked = calculate_personal_kd(
        "coffee.example",
        "coffee beans",
        pages,
        links,
        ranking_position=None,
        ranking_status="not_in_top_results",
    )
    assert unranked["factors"]["ranking_strength"]["status"] == "measured"
    assert unranked["factors"]["ranking_strength"]["value"] == 0.0

    ordinal = calculate_personal_kd(
        "intel.example",
        "core i5 gen 8",
        [
            {
                "hostname": "intel.example",
                "url": "https://intel.example/i5",
                "title": "8th Generation Intel Core i5",
                "headings": {"h1": ["8th Generation Intel Core i5"]},
                "body_text": "8th generation Intel Core i5 processors.",
            }
        ],
        [],
        ranking_position=3,
    )
    assert ordinal["factors"]["content_relevance"]["value"] > 0
    assert ordinal["site_inputs"]["matched_keyword_tokens"] == 4

    domain_backlinks = calculate_personal_kd(
        "coffee.example",
        "coffee beans",
        pages,
        [
            {
                "source_url": "https://news.example/review",
                "target_url": "https://www.coffee.example/other-page",
            }
        ],
        ranking_position=3,
    )
    assert domain_backlinks["site_inputs"]["referring_domains"] == 1
    assert domain_backlinks["factors"]["backlink_strength"]["value"] == 10.0


def test_discover_domain_with_seed_keeps_domain_discovery_and_filters(client):
    import asyncio
    from shared.crawler.store import get_store

    store = get_store()
    asyncio.run(store.upsert_page(
        asyncio.run(store.upsert_url(
            "https://coffee.example/beans",
            hostname="coffee.example",
            crawl_status="fetched_successfully",
        ))["id"],
        http_status=200,
        title="Coffee beans guide",
        headings={"h1": ["Coffee beans guide"]},
        body_text="Buy coffee beans and espresso beans.",
    ))
    response = client.post(
        "/api/module-01/keywords/discover/domain",
        json={"domain": "coffee.example", "keyword": "guide"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload.get("status") == "ok"
    assert payload.get("seed_filter") == "guide"
    rows = payload.get("discovered_keywords") or payload.get("keywords") or []
    assert rows
    assert all("guide" in str(row.get("keyword") or "").lower() or "guide" in str(row.get("normalized_keyword") or "").lower() for row in rows)
    assert payload.get("total_discovered", 0) >= len(rows)

    unmatched = client.post(
        "/api/module-01/keywords/discover/domain",
        json={"domain": "coffee.example", "keyword": "unmatched_seed"},
    )
    assert unmatched.status_code == 200
    assert unmatched.json().get("status") == "ok"
    assert len(unmatched.json().get("keywords") or []) == payload["total_discovered"]


def test_plain_crawl_message_explains_partial_save():
    message = plain_crawl_message(hostname="www.sap.com", saved_pages=1, attempted=12, failed=11)
    assert "Saved 1 page from sap.com" in message
    assert "tried 12 pages" in message
    assert "11 pages could not be saved" in message
    assert "at least 2 saved pages" in message
    assert "indexed" not in message.lower()
    assert "Module 01" not in message


def test_cannibalization_crawl_endpoint_is_bounded(client, monkeypatch):
    called = {}

    async def fake_crawl(domain, urls, **kwargs):
        called["domain"] = domain
        called["urls"] = urls
        called["kwargs"] = kwargs
        seeds = urls or [kwargs.get("start_url")]
        return {"started": True, "seeds": seeds, "indexed_urls": seeds, "pages_indexed": len(seeds), "message": "ok"}

    monkeypatch.setattr(
        "modules.module_01_keyword_research.cannibalization.routes.crawl_module_domain_pages",
        fake_crawl,
    )
    headers = auth_header(client)
    resp = client.post(
        "/api/module-01/cannibalization/crawl",
        json={"domain": "docs.python.org", "urls": ["https://docs.python.org/3/", "https://docs.python.org/3/tutorial/"]},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["domain"] == "docs.python.org"
    assert called["domain"] == "docs.python.org"
    assert len(called["urls"]) == 2
    default = client.post(
        "/api/module-01/cannibalization/crawl",
        json={"domain": "https://www.mi.com/us/"},
        headers=headers,
    )
    assert default.status_code == 200
    assert default.json()["domain"] == "mi.com"
    assert called["urls"] == []
    assert called["kwargs"]["path"] == "/us"
    assert called["kwargs"]["start_url"].startswith("https://www.mi.com/us")


def test_analytics_collect_accepts_occurred_at_and_date_filter(client):
    headers = auth_header(client)
    site = client.post("/api/module-01/analytics/sites", json={"name": "Hist", "domain": "hist.example"}, headers=headers).json()
    event = client.post(
        f"/api/module-01/analytics/sites/{site['id']}/collect",
        json={"event_name": "page_view", "visitor_id": "v1", "session_id": "s1", "page_url": "/", "occurred_at": "2026-01-15T10:00:00+00:00"},
        headers=headers,
    )
    assert event.status_code == 200
    assert str(event.json().get("occurred_at")).startswith("2026-01-15")
    dashboard = client.get(
        f"/api/module-01/analytics/sites/{site['id']}/dashboard",
        params={"start": "2026-01-15", "end": "2026-01-15"},
        headers=headers,
    ).json()
    assert dashboard["page_views"] == 1
    outside = client.get(
        f"/api/module-01/analytics/sites/{site['id']}/dashboard",
        params={"start": "2026-02-01", "end": "2026-02-02"},
        headers=headers,
    ).json()
    assert outside["page_views"] == 0
