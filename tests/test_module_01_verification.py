"""Focused Module 01 verification for explorer, ranking, analytics, PKD, cannibalization, maps, and AI."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.cannibalization.analysis import detect_cannibalization
from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
from modules.module_01_keyword_research.keywords_explorer.repository import reset_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.service import (
    get_keywords_explorer_service,
    reset_keywords_explorer_service,
)
from modules.module_01_keyword_research.shared_services.crawler_adapter import get_crawler_adapter
from modules.module_01_keyword_research.shared_services.repository import get_module_repository, reset_module_repository
from modules.module_01_keyword_research.shared_services.service import (
    get_keyword_research_service,
    reset_keyword_research_service,
)
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_verification():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_module_repository()
    reset_keyword_research_service()
    yield


async def seed_page(url: str, hostname: str, title: str, html: str, headings: dict, meta: str | None = None) -> None:
    store = get_store()
    domain = await store.upsert_domain(hostname, url_count=2)
    url_row = await store.upsert_url(
        url,
        hostname=hostname,
        scheme="https",
        domain_id=domain["id"],
        crawl_status="fetched_successfully",
        inlink_count=2,
    )
    await store.upsert_page(
        url_row["id"],
        http_status=200,
        title=title,
        meta_description=meta or title,
        headings=headings,
        html=html,
        final_url=url,
    )


def auth_header(client, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post("/api/module-01/session", json={"email": email})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.mark.asyncio
async def test_keywords_explorer_empty_and_populated_discovery(client):
    empty = client.post("/api/module-01/keywords/discover/domain", json={"domain": "empty.example"})
    assert empty.status_code == 200
    assert empty.json()["status"] == "no_crawler_data"
    assert empty.json()["keywords"] == []
    assert empty.json()["search_volume"] is None

    await seed_page(
        "https://coffee.example/beans",
        "coffee.example",
        "Best Coffee Beans Guide",
        "<html><body><h1>Best Coffee Beans</h1><p>How to brew arabica coffee beans.</p></body></html>",
        {"h1": ["Best Coffee Beans"], "h2": ["How to brew coffee"]},
    )
    await seed_page(
        "https://coffee.example/best-beans",
        "coffee.example",
        "Best Coffee Beans Review",
        "<html><body><h1>Best Coffee Beans Review</h1><p>Compare the best coffee beans.</p></body></html>",
        {"h1": ["Best Coffee Beans Review"]},
    )
    discovered = client.post(
        "/api/module-01/keywords/discover/domain",
        json={"domain": "coffee.example", "market": "US"},
    )
    assert discovered.json()["status"] == "ok"
    assert discovered.json()["keywords"]
    assert all(item["search_volume"] is None and item["cpc"] is None for item in discovered.json()["keywords"])
    seed = client.post("/api/module-01/keywords/discover/seed", json={"keyword": "coffee beans", "market": "US"})
    assert seed.status_code == 200
    keyword_id = discovered.json()["keywords"][0]["id"]
    related = client.get(f"/api/module-01/keywords/{keyword_id}/related")
    difficulty = client.get(f"/api/module-01/keywords/{keyword_id}/difficulty")
    clustered = client.post("/api/module-01/keywords/clustering/run", json={"market": "US"})
    topics = client.get("/api/module-01/keywords/topics", params={"market": "US"})
    overview = client.get(f"/api/module-01/keywords/{keyword_id}/overview")
    assert related.status_code == 200
    assert 0 <= difficulty.json()["difficulty"] <= 100
    assert clustered.status_code == 200
    assert topics.status_code == 200
    assert overview.json()["search_volume_trend"] == []
    assert overview.json()["serp"]["status"] == "unavailable"
    await get_module_repository().add_metric_history(
        keyword_id=keyword_id,
        metric_name="search_volume",
        metric_value=None,
        metric_status="unavailable",
        market="US",
        device="desktop",
        source="authorized_import",
    )
    history = client.get(f"/api/module-01/keywords/{keyword_id}/overview")
    assert history.json()["search_volume_trend"]
    assert history.json()["search_volume_trend"][0]["metric_value"] is None
    market_list = client.get("/api/module-01/keywords", params={"market": "GB"})
    assert market_list.json()["total"] == 0


def test_rank_tracker_competitors_sov_serp_and_unavailable_state(client):
    headers = auth_header(client)
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "device": "mobile", "country": "US"},
        headers=headers,
    ).json()
    assert project["device"] == "mobile"
    for keyword in ["coffee beans", "best coffee beans"]:
        added = client.post(
            f"/api/module-01/rank-tracker/projects/{project['id']}/keywords",
            json={"keyword": keyword, "tags": ["core"], "group_name": "beans"},
            headers=headers,
        )
        assert added.status_code == 200
    competitor = client.post(
        f"/api/module-01/rank-tracker/projects/{project['id']}/competitors",
        json={"domain": "tea.example"},
        headers=headers,
    )
    assert competitor.status_code == 200
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project['id']}/check", headers=headers)
    assert checked.json()["status"] == "unavailable"
    assert all(row["position"] is None for row in checked.json()["results"])
    assert {row["domain"] for row in checked.json()["results"]} == {"coffee.example", "tea.example"}
    pending = client.get(f"/api/module-01/rank-tracker/projects/{project['id']}/reports", headers=headers).json()
    pending_row = next(row for row in pending["current_ranking_report"] if row["keyword"] == "coffee beans")
    assert pending_row["competitors"][0]["domain"] == "tea.example"
    assert pending_row["competitors"][0]["position"] is None
    assert pending_row["competitors"][0]["position_status"] == "unavailable"
    imported = client.post(
        f"/api/module-01/rank-tracker/projects/{project['id']}/rankings/import",
        json={
            "source": "authorized_import",
            "rows": [
                {
                    "keyword": "coffee beans",
                    "position": 2,
                    "serp_features": ["featured_snippet"],
                    "featured_snippet": True,
                },
                {"keyword": "best coffee beans", "position": 11},
                {"keyword": "coffee beans", "domain": "tea.example", "position": 5},
                {"keyword": "best coffee beans", "domain": "tea.example", "position": 8},
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project['id']}/reports", headers=headers).json()
    assert reports["project"]["device"] == "mobile"
    assert reports["current_ranking_report"][0]["tags"] == ["core"]
    assert reports["current_ranking_report"][0]["group_name"] == "beans"
    assert reports["ranking_history_report"]
    assert reports["ranking_distribution_report"]["1-3"] == 1
    assert reports["serp_features_report"]
    assert reports["share_of_voice_report"]["share_of_voice"]
    assert reports["visibility_report"]["weighted_visibility"] != reports["top_ten_coverage"]["top_ten_coverage"]
    assert len(reports["competitor_comparison_report"]) == 2
    coffee_row = next(row for row in reports["current_ranking_report"] if row["keyword"] == "coffee beans")
    assert coffee_row["competitors"][0]["position"] == 5


def test_gsc_and_first_party_analytics_reports(client):
    headers = auth_header(client)
    status = client.get("/api/module-01/gsc/status", headers=headers).json()
    assert status["connected"] is False
    prop = client.post("/api/module-01/gsc/properties", json={"property_url": "https://coffee.example/"}, headers=headers).json()
    imported = client.post(
        f"/api/module-01/gsc/properties/{prop['id']}/import",
        json={
            "source": "authorized_gsc_export",
            "totals": {"clicks": 40, "impressions": 2000},
            "rows": [
                {
                    "observed_date": "2026-12-03",
                    "query": "coffee beans",
                    "page": "/beans",
                    "device": "DESKTOP",
                    "country": "usa",
                    "clicks": 10,
                    "impressions": 500,
                },
                {
                    "observed_date": "2026-12-03",
                    "query": None,
                    "page": "/hidden",
                    "query_visibility": "anonymized",
                    "clicks": 0,
                    "impressions": 0,
                },
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    report = client.get(f"/api/module-01/gsc/properties/{prop['id']}/reports", headers=headers).json()
    assert report["connected"] is False
    assert report["query_performance_report"][0]["ctr"] == 2.0
    assert report["device_report"]["DESKTOP"]["clicks"] == 10
    assert imported.json()["report"]["hidden_queries"]["hidden_or_anonymized_clicks"] == 30
    assert report["hidden_queries"]["hidden_or_anonymized_clicks"] == 30

    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Coffee", "domain": "coffee.example"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/collect",
        json={
            "event_name": "page_view",
            "visitor_id": "v1",
            "session_id": "s1",
            "page_url": "/",
            "source": "organic",
            "device": "mobile",
        },
    )
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/collect",
        json={
            "event_name": "signup",
            "visitor_id": "v1",
            "session_id": "s1",
            "page_url": "/signup",
            "source": "organic",
            "device": "mobile",
        },
    )
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/collect",
        json={
            "event_name": "outbound_click",
            "visitor_id": "v2",
            "session_id": "s2",
            "page_url": "/beans",
            "source": "referral",
            "device": "desktop",
        },
    )
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/funnels",
        json={"name": "Signup", "steps": ["/", "/signup"]},
        headers=headers,
    )
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["source"] == "first_party"
    assert dashboard["page_views"] == 1
    assert dashboard["sessions"] == 2
    assert dashboard["custom_events"]["signup"] == 1
    assert dashboard["outbound_clicks"] == 1
    assert dashboard["devices"]["mobile"] == 2
    assert dashboard["traffic_sources"]["organic"] == 2
    assert dashboard["funnels"][0]["steps"][1]["sessions"] == 1
    assert dashboard["ga_import"]["status"] == "disconnected"


@pytest.mark.asyncio
async def test_personal_kd_uses_domain_content_and_missing_signals():
    await seed_page(
        "https://coffee.example/beans",
        "coffee.example",
        "Best Coffee Beans Guide",
        "<html><body><h1>Best Coffee Beans</h1><p>Buy arabica coffee beans for espresso.</p></body></html>",
        {"h1": ["Best Coffee Beans"]},
    )
    await seed_page(
        "https://tea.example/leaves",
        "tea.example",
        "Green Tea Leaves",
        "<html><body><h1>Green Tea</h1><p>Loose leaf tea brewing.</p></body></html>",
        {"h1": ["Green Tea"]},
    )
    adapter = get_crawler_adapter()
    pages = await adapter.load_pages()
    links = await adapter.list_links()
    coffee = calculate_personal_kd("coffee.example", "coffee beans", pages, links)
    tea = calculate_personal_kd("tea.example", "coffee beans", pages, links)
    ranked = calculate_personal_kd("coffee.example", "coffee beans", pages, links, ranking_position=3)
    missing = calculate_personal_kd("missing.example", "coffee beans", pages, links)
    assert coffee["general_kd"] == tea["general_kd"]
    assert coffee["personal_kd"] != coffee["general_kd"]
    assert coffee["factors"]["content_relevance"]["value"] > tea["factors"]["content_relevance"]["value"]
    assert coffee["factors"]["title_heading_relevance"]["status"] == "measured"
    assert "ranking_strength" in coffee["missing_signals"]
    assert ranked["factors"]["ranking_strength"]["status"] == "measured"
    assert ranked["personal_kd"] <= coffee["personal_kd"]
    assert missing["factors"]["content_relevance"]["status"] == "unavailable"
    assert "content_relevance" in missing["missing_signals"]
    ease_inputs = [
        name
        for name, payload in coffee["factors"].items()
        if name != "general_kd" and payload["status"] != "unavailable"
    ]
    assert ease_inputs
    assert coffee["method"] == "personal_kd_v1"
    assert "not a renamed copy of general KD" in coffee["disclaimer"]


@pytest.mark.asyncio
async def test_cannibalization_overlap_history_and_dismissal(client):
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
    await seed_page(
        "https://coffee.example/careers",
        "coffee.example",
        "Careers and Office Hours",
        "<html><body><h1>Join the team</h1><p>We mention arabica coffee beans once in a warehouse note.</p></body></html>",
        {"h1": ["Join the team"], "h2": ["Office hours"]},
    )
    pages = await get_crawler_adapter().pages_for_domain("coffee.example")
    cases = detect_cannibalization("coffee.example", pages)
    assert cases
    competing = {url["url"] for case in cases for url in case["urls"]}
    assert "https://coffee.example/beans" in competing
    assert "https://coffee.example/best-beans" in competing
    similar_only = [
        case
        for case in cases
        if {item["url"] for item in case["urls"]} == {"https://coffee.example/careers", "https://coffee.example/beans"}
        or {item["url"] for item in case["urls"]} == {"https://coffee.example/careers"}
    ]
    assert not similar_only or all(len(case["urls"]) >= 2 for case in similar_only)
    first = client.post("/api/module-01/cannibalization/run", json={"domain": "coffee.example"}, headers=headers)
    assert first.status_code == 200
    assert first.json()["count"] >= 1
    assert first.json()["pages_indexed"] >= 2
    assert first.json()["indexed_urls"]
    case_id = first.json()["cases"][0]["id"]
    second = client.post("/api/module-01/cannibalization/run", json={"domain": "coffee.example"}, headers=headers)
    listed = client.get("/api/module-01/cannibalization", headers=headers).json()
    history = next(item["history"] for item in listed["cases"] if item["id"] == case_id)
    assert len(history) >= 2
    reviewed = client.patch(
        f"/api/module-01/cannibalization/{case_id}",
        json={"review_status": "reviewed", "notes": "checked"},
        headers=headers,
    )
    assert reviewed.json()["review_status"] == "reviewed"
    dismissed = client.patch(
        f"/api/module-01/cannibalization/{case_id}",
        json={"review_status": "dismissed", "notes": "false positive"},
        headers=headers,
    )
    assert dismissed.json()["review_status"] == "dismissed"
    assert second.json()["count"] >= 1


def test_map_rank_history_dates_and_unavailable_cells(client):
    headers = auth_header(client)
    created = client.post(
        "/api/module-01/map-rank/projects",
        json={
            "keyword": "coffee shop",
            "latitude": 40.7128,
            "longitude": -74.006,
            "radius_km": 2.5,
            "grid_size": 3,
            "domain": "coffee.example",
        },
        headers=headers,
    ).json()
    detail = client.get(f"/api/module-01/map-rank/projects/{created['id']}", headers=headers).json()
    assert len(detail["cells"]) == 9
    assert float(detail["radius_km"]) == 2.5
    assert all(cell["position"] is None for cell in detail["cells"])
    assert all(cell["position_status"] == "unavailable" for cell in detail["cells"])
    center = next(cell for cell in detail["cells"] if cell["row_index"] == 1 and cell["col_index"] == 1)
    assert center["latitude"] == 40.7128
    assert center["longitude"] == -74.006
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
                    "tracked_at": "2026-12-01T00:00:00+00:00",
                }
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    dated = client.get(
        f"/api/module-01/map-rank/projects/{created['id']}",
        params={"tracked_on": "2026-12-01"},
        headers=headers,
    ).json()
    assert "2026-12-01" in dated["available_dates"]
    ranked = next(cell for cell in dated["cells"] if cell["row_index"] == 1 and cell["col_index"] == 1)
    missing = next(cell for cell in dated["cells"] if not (cell["row_index"] == 1 and cell["col_index"] == 1))
    assert ranked["position"] == 4
    assert missing["position"] is None
    assert missing["position_status"] == "unavailable"
    other_day = client.get(
        f"/api/module-01/map-rank/projects/{created['id']}",
        params={"tracked_on": "2026-12-02"},
        headers=headers,
    ).json()
    assert all(cell["position"] is None for cell in other_day["cells"])
    compared = client.get(
        f"/api/module-01/map-rank/projects/{created['id']}/compare",
        params={"date_a": "2026-12-01", "date_b": "2026-12-02"},
        headers=headers,
    ).json()
    assert compared["cells"]
    assert any(cell["status_b"] == "unavailable" for cell in compared["cells"])


def test_ai_visibility_keeps_platforms_and_rankings_separate(client):
    headers = auth_header(client)
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/rank-tracker/projects/{project['id']}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    client.post(
        f"/api/module-01/rank-tracker/projects/{project['id']}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 3}]},
        headers=headers,
    )
    imported = client.post(
        "/api/module-01/ai-visibility/import",
        json={
            "source": "authorized_ai_export",
            "rows": [
                {
                    "platform": "assistant-a",
                    "prompt": "best coffee",
                    "mention_type": "brand",
                    "brand": "Coffee Co",
                    "cited_url": "https://coffee.example/beans",
                },
                {
                    "platform": "assistant-b",
                    "prompt": "best coffee",
                    "mention_type": "citation",
                    "brand": "Coffee Co",
                    "cited_url": "https://coffee.example/best-beans",
                    "competitor": "Tea Co",
                },
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    ai = client.get("/api/module-01/ai-visibility", headers=headers).json()
    platforms = {item["platform"] for item in ai["mentions"]}
    assert platforms == {"assistant-a", "assistant-b"}
    assert any(item["cited_url"] == "https://coffee.example/beans" for item in ai["mentions"])
    assert any(item["brand"] == "Coffee Co" for item in ai["mentions"])
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project['id']}/reports", headers=headers).json()
    assert reports["current_ranking_report"][0]["position"] == 3
    assert "never combined" in ai["disclaimer"]
    assert "position" not in ai["mentions"][0]
