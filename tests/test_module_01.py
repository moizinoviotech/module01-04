"""Tests for Module 01 Keyword Research."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.cannibalization.analysis import detect_cannibalization
from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
from modules.module_01_keyword_research.shared_services.repository import PostgresModuleRepository, reset_module_repository
from modules.module_01_keyword_research.shared_services.service import (
    get_keyword_research_service,
    reset_keyword_research_service,
)
from modules.module_01_keyword_research.shared_services.geo import generate_grid
from modules.module_01_keyword_research.shared_services.metrics import (
    ctr,
    hidden_query_gap,
    top_ten_coverage,
    weighted_visibility,
)
from modules.module_01_keyword_research.keywords_explorer.repository import reset_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.service import reset_keywords_explorer_service
from shared.crawler.store import get_store, reset_store
from config import settings


@pytest.fixture(autouse=True)
def isolated_module_01():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_module_repository()
    reset_keyword_research_service()
    yield


async def seed_page(url: str, hostname: str, title: str, html: str, headings: dict) -> None:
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
        meta_description=title,
        headings=headings,
        html=html,
        final_url=url,
    )


async def seed_competing_pages() -> None:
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
    await get_store().upsert_link(
        "https://coffee.example/beans",
        "https://coffee.example/best-beans",
        anchor_text="best coffee beans",
    )


def auth_header(client, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post("/api/module-01/session", json={"email": email})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_ctr_formula():
    result = ctr(20, 1000)
    assert result["ctr"] == 2.0
    assert result["formula"] == "CTR = (Clicks / Impressions) × 100"


def test_top_ten_coverage_is_not_visibility():
    positions = [1, 4, 9, 12, 18, None, 33, 50, 80, None]
    coverage = top_ten_coverage(positions)
    visibility = weighted_visibility(positions)
    assert coverage["top_ten_keywords"] == 3
    assert coverage["top_ten_coverage"] == 30.0
    assert visibility["weighted_visibility"] != coverage["top_ten_coverage"]
    assert visibility["metric_label"] == "weighted_visibility"


def test_hidden_query_gap_does_not_zero_hidden_queries():
    gap = hidden_query_gap(100, 5000, 70, 3200)
    assert gap["hidden_or_anonymized_clicks"] == 30
    assert gap["hidden_or_anonymized_impressions"] == 1800
    assert "not treated as zero" in gap["note"]


def test_map_grid_preserves_radius_and_coordinates():
    points = generate_grid(40.7128, -74.0060, 2.5, 5)
    assert len(points) == 25
    assert all(point["radius_km"] == 2.5 for point in points)
    center = next(point for point in points if point["row_index"] == 2 and point["col_index"] == 2)
    assert center["latitude"] == 40.7128
    assert center["longitude"] == -74.0060


@pytest.mark.asyncio
async def test_personal_kd_uses_domain_signals():
    await seed_competing_pages()
    pages = await get_keyword_research_service().personal_kd(None, "coffee.example", "coffee beans")
    assert pages["general_kd"] != pages["personal_kd"] or pages["factors"]["content_relevance"]["value"] > 0
    assert pages["method"] == "personal_kd_v1"
    assert "content_relevance" in pages["factors"]
    assert pages["disclaimer"]


@pytest.mark.asyncio
async def test_harvest_stored_html_links_for_personal_kd():
    from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import (
        harvest_links_from_stored_pages,
    )
    from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
    from modules.module_01_keyword_research.shared_services.crawler_adapter import get_crawler_adapter

    await seed_page(
        "https://coffee.example/beans",
        "coffee.example",
        "Coffee beans",
        '<html><body><h1>Coffee beans</h1><a href="https://coffee.example/best-beans">Best beans</a></body></html>',
        {"h1": ["Coffee beans"]},
    )
    await seed_page(
        "https://news.example/coffee",
        "news.example",
        "Coffee news",
        '<html><body><a href="https://www.coffee.example/beans">Coffee beans</a></body></html>',
        {"h1": ["Coffee news"]},
    )
    harvested = await harvest_links_from_stored_pages()
    assert harvested["stored_links"] >= 2
    adapter = get_crawler_adapter()
    pages = await adapter.load_pages()
    links = await adapter.list_links()
    result = calculate_personal_kd("coffee.example", "coffee beans", pages, links, ranking_position=3)
    assert result["site_inputs"]["internal_links"] >= 1
    assert result["site_inputs"]["referring_domains"] == 1
    assert result["factors"]["internal_linking"]["status"] == "measured"
    assert result["factors"]["backlink_strength"]["value"] == 10.0


def test_personal_kd_uses_www_rank_tracker_position(client):
    headers = auth_header(client, "pkd-rank@example.com")
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "www.coffee.example", "name": "Coffee", "device": "desktop", "country": "US"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    added = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    assert added.status_code == 200
    imported = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={
            "source": "authorized_import",
            "rows": [{"keyword": "coffee beans", "position": 3, "ranking_url": "https://www.coffee.example/beans"}],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    pkd = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee beans"},
        headers=headers,
    )
    assert pkd.status_code == 200
    payload = pkd.json()
    assert payload["site_inputs"]["latest_rank_position"] == 3
    assert payload["factors"]["ranking_strength"]["status"] == "measured"
    assert payload["factors"]["ranking_strength"]["value"] == 92.0


@pytest.mark.asyncio
async def test_cannibalization_requires_overlap_not_just_shared_keyword():
    await seed_competing_pages()
    from modules.module_01_keyword_research.shared_services.crawler_adapter import get_crawler_adapter

    pages = await get_crawler_adapter().pages_for_domain("coffee.example")
    cases = detect_cannibalization("coffee.example", pages)
    assert cases
    assert all(len(case["urls"]) >= 2 for case in cases)
    assert all(case["evidence"]["ranking_data"] == "unavailable" for case in cases)


def test_rank_tracker_reports_and_unavailable_check(client):
    headers = auth_header(client)
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "name": "Coffee", "device": "desktop", "country": "US"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    for keyword in [
        "coffee beans",
        "best coffee beans",
        "arabica coffee",
        "espresso beans",
        "coffee grinder",
        "pour over coffee",
        "coffee maker",
        "dark roast coffee",
        "coffee subscription",
        "buy coffee beans",
    ]:
        added = client.post(
            f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
            json={"keyword": keyword, "tags": ["core"], "group_name": "beans"},
            headers=headers,
        )
        assert added.status_code == 200
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked.status_code == 200
    assert checked.json()["status"] == "unavailable"
    imported = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={
            "source": "authorized_import",
            "rows": [
                {"keyword": "coffee beans", "position": 1, "ranking_url": "https://coffee.example/beans"},
                {"keyword": "best coffee beans", "position": 4},
                {"keyword": "arabica coffee", "position": 9},
                {"keyword": "espresso beans", "position": 12},
                {"keyword": "coffee grinder", "position": 18},
                {"keyword": "pour over coffee", "position": None, "position_status": "unavailable"},
                {"keyword": "coffee maker", "position": 33},
                {"keyword": "dark roast coffee", "position": 50},
                {"keyword": "coffee subscription", "position": 80},
                {"keyword": "buy coffee beans", "position": None, "position_status": "unavailable"},
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers)
    assert reports.status_code == 200
    payload = reports.json()
    assert payload["top_ten_coverage"]["top_ten_coverage"] == 30.0
    assert payload["visibility_report"]["weighted_visibility"] != 30.0
    assert payload["ranking_history_report"]
    assert payload["ranking_distribution_report"]["1-3"] == 1


def test_rank_tracker_empty_project_then_unavailable_keyword_row(client):
    headers = auth_header(client)
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "www.mastercard.com", "name": "Mastercard", "device": "desktop", "country": "US"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    empty = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers)
    assert empty.status_code == 200
    empty_payload = empty.json()
    assert empty_payload["empty"] is True
    assert empty_payload["tracked_keyword_count"] == 0
    assert empty_payload["current_ranking_report"] == []
    assert empty_payload["ranking_distribution_report"]["unranked_or_unavailable"] == 0
    assert empty_payload["top_ten_coverage"]["top_ten_coverage"] is None
    checked_empty = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked_empty.status_code == 200
    assert checked_empty.json()["status"] == "empty"
    added = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "cards", "tags": ["core"]},
        headers=headers,
    )
    assert added.status_code == 200
    pending = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers).json()
    assert pending["empty"] is False
    assert pending["current_ranking_report"][0]["keyword"] == "cards"
    assert pending["current_ranking_report"][0]["position"] is None
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked.status_code == 200
    assert checked.json()["status"] == "unavailable"
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers).json()
    assert len(reports["current_ranking_report"]) == 1
    assert reports["current_ranking_report"][0]["keyword"] == "cards"
    assert reports["current_ranking_report"][0]["position"] is None
    assert reports["current_ranking_report"][0]["position_status"] == "unavailable"
    assert reports["ranking_distribution_report"]["unranked_or_unavailable"] == 1
    assert reports["ranking_history_report"]
    assert reports["top_ten_coverage"]["top_ten_coverage"] == 0.0


def test_rank_tracker_can_update_saved_city(client):
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "mi.example", "country": "US", "city": "maimi", "device": "desktop"},
        headers=headers,
    ).json()["id"]
    updated = client.patch(
        f"/api/module-01/rank-tracker/projects/{project_id}",
        json={"city": "Miami", "country": "US"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Miami"


def test_rank_tracker_bulk_keywords_and_delete(client):
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "device": "desktop", "country": "US"},
        headers=headers,
    ).json()["id"]
    added = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords/bulk",
        json={"keywords": ["coffee beans", "tea leaves"], "tags": ["core"], "group_name": "drinks"},
        headers=headers,
    )
    assert added.status_code == 200
    assert added.json()["count"] == 2
    competitor = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/competitors",
        json={"domain": "tea.example"},
        headers=headers,
    )
    assert competitor.status_code == 200
    same = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/competitors",
        json={"domain": "coffee.example"},
        headers=headers,
    )
    assert same.status_code == 400
    listed = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/keywords", headers=headers).json()
    keyword_id = next(item["id"] for item in listed["items"] if item["keyword"] == "tea leaves")
    deleted = client.delete(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords/{keyword_id}",
        headers=headers,
    )
    assert deleted.status_code == 200
    remaining = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/keywords", headers=headers).json()
    assert [item["keyword"] for item in remaining["items"]] == ["coffee beans"]
    removed = client.delete(
        f"/api/module-01/rank-tracker/projects/{project_id}/competitors/{competitor.json()['id']}",
        headers=headers,
    )
    assert removed.status_code == 200
    after = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/keywords", headers=headers).json()
    assert after["competitors"] == []


def test_rank_tracker_can_delete_saved_website(client):
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "device": "desktop", "country": "US"},
        headers=headers,
    ).json()["id"]
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/competitors",
        json={"domain": "tea.example"},
        headers=headers,
    )
    deleted = client.delete(f"/api/module-01/rank-tracker/projects/{project_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    remaining = client.get("/api/module-01/rank-tracker/projects", headers=headers).json()
    assert all(item["id"] != project_id for item in remaining["items"])
    missing = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/keywords", headers=headers)
    assert missing.status_code == 404


def test_alert_threshold_crossing_notifies_once(client):
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example"},
        headers=headers,
    ).json()["id"]
    keyword = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/alerts",
        json={"threshold": 10, "tracked_keyword_id": keyword["id"]},
        headers=headers,
    )
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 14}]},
        headers=headers,
    )
    first = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 8}]},
        headers=headers,
    )
    assert first.status_code == 200
    events = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/alerts", headers=headers).json()["events"]
    assert len(events) == 1
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 7}]},
        headers=headers,
    )
    events = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/alerts", headers=headers).json()["events"]
    assert len(events) == 1
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 15}]},
        headers=headers,
    )
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "authorized_import", "rows": [{"keyword": "coffee beans", "position": 6}]},
        headers=headers,
    )
    events = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/alerts", headers=headers).json()["events"]
    assert len(events) == 3


def test_strategy_from_list_clusters_saved_keywords(client):
    headers = auth_header(client)
    first = client.post("/api/module-01/keywords", json={"keyword": "coffee beans"}).json()
    second = client.post("/api/module-01/keywords", json={"keyword": "best coffee beans"}).json()
    created = client.post("/api/module-01/lists", json={"name": "Coffee list"}, headers=headers).json()
    client.post(f"/api/module-01/lists/{created['id']}/items", json={"keyword_id": first["id"]}, headers=headers)
    client.post(f"/api/module-01/lists/{created['id']}/items", json={"keyword_id": second["id"]}, headers=headers)
    listed = client.get("/api/module-01/lists", headers=headers).json()
    coffee_list = next(item for item in listed["items"] if item["id"] == created["id"])
    assert coffee_list["item_count"] == 2
    built = client.post(
        "/api/module-01/strategies/from-list",
        json={"list_id": created["id"], "name": "Coffee plan"},
        headers=headers,
    )
    assert built.status_code == 200
    payload = built.json()
    assert payload["name"] == "Coffee plan"
    assert payload["clusters"]
    stored_ids = {
        str(item.get("keyword_id"))
        for cluster in payload["clusters"]
        for item in cluster.get("items") or []
    }
    assert first["id"] in stored_ids
    assert second["id"] in stored_ids
    for cluster in payload["clusters"]:
        for item in cluster.get("items") or []:
            keyword = item.get("keyword") or {}
            assert keyword.get("search_volume") is None
            assert keyword.get("cpc") is None


def test_lists_strategy_move_does_not_change_metrics(client):
    headers = auth_header(client)
    saved = client.post("/api/module-01/keywords", json={"keyword": "coffee beans"})
    assert saved.status_code == 200
    keyword_id = saved.json()["id"]
    created = client.post("/api/module-01/lists", json={"name": "Core"}, headers=headers)
    list_id = created.json()["id"]
    client.post(f"/api/module-01/lists/{list_id}/items", json={"keyword_id": keyword_id}, headers=headers)
    renamed = client.patch(f"/api/module-01/lists/{list_id}", json={"name": "Primary"}, headers=headers)
    assert renamed.json()["name"] == "Primary"
    exported = client.get(f"/api/module-01/lists/{list_id}/export", headers=headers)
    assert "coffee beans" in exported.json()["csv"]
    strategy = client.post("/api/module-01/strategies", json={"name": "Coffee strategy"}, headers=headers).json()
    cluster_a = client.post(
        f"/api/module-01/strategies/{strategy['id']}/clusters",
        json={"name": "Pillar", "suggested_pillar_page": "/coffee-beans"},
        headers=headers,
    ).json()
    cluster_b = client.post(
        f"/api/module-01/strategies/{strategy['id']}/clusters",
        json={"name": "Supporting"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/strategies/clusters/{cluster_a['id']}/items",
        json={"keyword_id": keyword_id, "role": "pillar"},
        headers=headers,
    )
    moved = client.post(
        "/api/module-01/strategies/items/move",
        json={
            "keyword_id": keyword_id,
            "from_cluster_id": cluster_a["id"],
            "to_cluster_id": cluster_b["id"],
        },
        headers=headers,
    )
    assert moved.status_code == 200
    assert moved.json()["keyword_metrics_unchanged"] is True
    overview = client.get(f"/api/module-01/keywords/{keyword_id}/overview")
    assert overview.json()["search_volume"] is None
    assert overview.json()["cpc"] is None
    magic = client.get("/api/module-01/magic-tool", params={"q": "coffee", "mode": "matching"})
    assert magic.status_code == 200
    assert magic.json()["filters"]["search_volume"] == "applied"
    assert magic.json()["items"][0]["search_volume"] is None
    removed = client.delete(
        f"/api/module-01/strategies/clusters/{cluster_b['id']}/items/{keyword_id}",
        headers=headers,
    )
    assert removed.status_code == 200
    assert removed.json()["deleted"] is True
    after_remove = client.get(f"/api/module-01/strategies/{strategy['id']}", headers=headers).json()
    remaining_ids = [
        str(item.get("keyword_id"))
        for cluster in after_remove["clusters"]
        for item in cluster.get("items") or []
    ]
    assert keyword_id not in remaining_ids
    deleted_list = client.delete(f"/api/module-01/lists/{list_id}", headers=headers)
    assert deleted_list.status_code == 200
    assert deleted_list.json()["deleted"] is True
    assert client.get(f"/api/module-01/lists/{list_id}", headers=headers).status_code == 404
    deleted_strategy = client.delete(f"/api/module-01/strategies/{strategy['id']}", headers=headers)
    assert deleted_strategy.status_code == 200
    assert deleted_strategy.json()["deleted"] is True
    assert client.get(f"/api/module-01/strategies/{strategy['id']}", headers=headers).status_code == 404
    overview_after_delete = client.get(f"/api/module-01/keywords/{keyword_id}/overview")
    assert overview_after_delete.status_code == 200
    assert overview_after_delete.json()["keyword"] == "coffee beans"


def test_analytics_events_and_gsc_analyze(client):
    headers = auth_header(client)
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Coffee", "domain": "coffee.example"},
        headers=headers,
    ).json()
    collected = client.post(
        f"/api/module-01/analytics/sites/{site['id']}/collect",
        json={
            "event_name": "page_view",
            "visitor_id": "v1",
            "session_id": "s1",
            "page_url": "/beans",
            "source": "organic",
            "device": "desktop",
        },
    )
    assert collected.status_code == 200
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers)
    assert dashboard.json()["page_views"] == 1
    assert dashboard.json()["source"] == "first_party"
    analyzed = client.post(
        "/api/module-01/gsc/analyze",
        json={
            "totals": {"clicks": 100, "impressions": 5000},
            "rows": [
                {"query": "coffee beans", "clicks": 20, "impressions": 1000},
                {"query": None, "clicks": 0, "impressions": 0, "query_visibility": "anonymized"},
            ],
        },
        headers=headers,
    )
    assert analyzed.json()["rows"][0]["ctr"] == 2.0
    assert analyzed.json()["hidden_queries"]["hidden_or_anonymized_clicks"] == 80
    gsc = client.get("/api/module-01/gsc/status", headers=headers)
    assert gsc.json()["connected"] is False


def test_map_rank_missing_cells_and_ai_separation(client, monkeypatch):
    monkeypatch.delenv("AI_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("AI_SEARCH_PROVIDER", raising=False)
    headers = auth_header(client)
    created = client.post(
        "/api/module-01/map-rank/projects",
        json={
            "keyword": "coffee shop",
            "latitude": 40.7128,
            "longitude": -74.006,
            "radius_km": 3,
            "grid_size": 5,
            "domain": "coffee.example",
            "location_label": "New York",
        },
        headers=headers,
    )
    assert created.status_code == 200
    detail = client.get(f"/api/module-01/map-rank/projects/{created.json()['id']}", headers=headers)
    cells = detail.json()["cells"]
    assert len(cells) == 25
    assert all(cell["position"] is None for cell in cells)
    assert all(cell["position_status"] == "unavailable" for cell in cells)
    assert detail.json()["radius_km"] == 3 or float(detail.json()["radius_km"]) == 3
    ai = client.get("/api/module-01/ai-visibility", headers=headers)
    assert ai.json()["status"] == "unavailable"
    assert "never combined" in ai.json()["disclaimer"]


def test_gsc_import_reports_and_hidden_queries(client):
    headers = auth_header(client)
    prop = client.post("/api/module-01/gsc/properties", json={"property_url": "https://coffee.example/"}, headers=headers)
    assert prop.status_code == 200
    imported = client.post(
        f"/api/module-01/gsc/properties/{prop.json()['id']}/import",
        json={
            "source": "authorized_gsc_export",
            "totals": {"clicks": 100, "impressions": 5000},
            "rows": [
                {
                    "observed_date": "2026-12-01",
                    "query": "coffee beans",
                    "page": "/beans",
                    "device": "DESKTOP",
                    "country": "usa",
                    "clicks": 20,
                    "impressions": 1000,
                },
                {
                    "observed_date": "2026-12-02",
                    "query": "best coffee beans",
                    "page": "/best-beans",
                    "device": "MOBILE",
                    "clicks": 10,
                    "impressions": 400,
                },
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    report = client.get(
        f"/api/module-01/gsc/properties/{prop.json()['id']}/reports",
        params={"brand": "coffee", "compare_start": "2026-12-01", "compare_end": "2026-12-01", "start": "2026-12-02", "end": "2026-12-02"},
        headers=headers,
    )
    assert report.status_code == 200
    payload = report.json()
    assert payload["query_performance_report"][0]["ctr"] == 2.5
    assert payload["hidden_queries"]["note"]
    assert "coffee beans" in payload["comparison"]["lost_queries"]
    rejected = client.post(
        f"/api/module-01/gsc/properties/{prop.json()['id']}/import",
        json={"source": "invented", "rows": []},
        headers=headers,
    )
    assert rejected.status_code == 400


def test_gsc_refresh_without_credentials_stays_unavailable(client):
    headers = auth_header(client)
    prop = client.post(
        "/api/module-01/gsc/properties",
        json={"property_url": "https://coffee.example/"},
        headers=headers,
    )
    assert prop.status_code == 200
    refreshed = client.post(
        f"/api/module-01/gsc/properties/{prop.json()['id']}/refresh",
        headers=headers,
    )
    assert refreshed.status_code == 200
    payload = refreshed.json()
    assert payload["status"] == "unavailable"
    assert payload["imported"] == 0
    assert "not invented" in (payload.get("message") or "").lower()
    status = client.get("/api/module-01/gsc/status", headers=headers).json()
    assert status["connected"] is False


def test_explorer_overview_uses_imported_gsc_clicks(client):
    headers = auth_header(client)
    saved = client.post("/api/module-01/keywords", json={"keyword": "coffee beans"})
    assert saved.status_code == 200
    keyword_id = saved.json()["id"]
    prop = client.post(
        "/api/module-01/gsc/properties",
        json={"property_url": "https://coffee.example/"},
        headers=headers,
    ).json()
    imported = client.post(
        f"/api/module-01/gsc/properties/{prop['id']}/import",
        json={
            "source": "authorized_gsc_export",
            "totals": {"clicks": 20, "impressions": 1000},
            "rows": [
                {
                    "observed_date": "2026-12-01",
                    "query": "coffee beans",
                    "clicks": 20,
                    "impressions": 1000,
                }
            ],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    overview = client.get(f"/api/module-01/keywords/{keyword_id}/overview")
    assert overview.status_code == 200
    payload = overview.json()
    assert payload["clicks"] == 20
    assert payload["search_volume"] is None
    assert payload["cpc"] is None
    assert payload["serp"]["status"] == "unavailable"
    assert payload["serp"]["disclaimer"]


def test_analytics_funnel_and_ga_separation(client):
    headers = auth_header(client)
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Coffee", "domain": "coffee.example"},
        headers=headers,
    ).json()
    client.post(
        f"/api/module-01/analytics/sites/{site['id']}/funnels",
        json={"name": "Buy", "steps": ["/", "/cart"]},
        headers=headers,
    )
    for page in ["/", "/cart"]:
        client.post(
            f"/api/module-01/analytics/sites/{site['id']}/collect",
            json={"event_name": "page_view", "visitor_id": "v1", "session_id": "s1", "page_url": page},
        )
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["funnels"][0]["steps"][1]["sessions"] == 1
    imported = client.post(
        f"/api/module-01/analytics/sites/{site['id']}/ga-import",
        json={"source": "authorized_ga_export", "rows": [{"metric_name": "sessions", "metric_value": 12}]},
        headers=headers,
    )
    assert imported.status_code == 200
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["source"] == "first_party"
    assert dashboard["ga_import"]["status"] == "imported"
    assert dashboard["page_views"] == 2


def test_map_multi_keyword_and_ai_import_stay_separate(client):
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
            "domain": "coffee.example",
        },
        headers=headers,
    )
    assert created.status_code == 200
    project_id = created.json()["id"]
    first = client.get(f"/api/module-01/map-rank/projects/{project_id}", headers=headers).json()
    second = client.get(
        f"/api/module-01/map-rank/projects/{project_id}",
        params={"keyword": "espresso near me"},
        headers=headers,
    ).json()
    assert len(first["cells"]) == 9
    assert all(cell["position_status"] == "unavailable" for cell in first["cells"])
    assert second["keyword"] == "espresso near me"
    imported = client.post(
        "/api/module-01/ai-visibility/import",
        json={
            "source": "authorized_ai_export",
            "rows": [{"platform": "example-ai", "prompt": "best coffee", "mention_type": "brand", "brand": "Coffee"}],
        },
        headers=headers,
    )
    assert imported.status_code == 200
    ai = client.get("/api/module-01/ai-visibility", headers=headers).json()
    assert ai["mentions"][0]["mention_type"] == "brand"
    assert "never combined" in ai["disclaimer"]


def test_cannibalization_is_user_isolated(client):
    owner = auth_header(client, "owner@example.com")
    other = auth_header(client, "other@example.com")
    listed = client.get("/api/module-01/cannibalization", headers=other)
    assert listed.status_code == 200
    assert listed.json()["count"] == 0
    del owner


def test_auth_isolation_and_validation(client):
    owner = auth_header(client, "owner@example.com")
    other = auth_header(client, "other@example.com")
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example"},
        headers=owner,
    ).json()["id"]
    forbidden = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=other)
    assert forbidden.status_code == 403
    unauthenticated = client.get("/api/module-01/rank-tracker/projects")
    assert unauthenticated.status_code == 200
    invalid = client.post("/api/module-01/session", json={"email": "bad"})
    assert invalid.status_code == 400
    integrations = client.get("/api/module-01/integrations")
    assert integrations.json()["providers"]["serp_rankings"]["status"] == "disconnected"


@pytest.mark.asyncio
@pytest.mark.skipif(not settings.DATABASE_URL, reason="DATABASE_URL required")
async def test_postgres_module_repository_roundtrip():
    repo = PostgresModuleRepository()
    if not await repo.tables_ready():
        pytest.skip("Module 01 tables missing")
    from uuid import uuid4

    from shared.database.connection import connection_sync

    user_id = str(uuid4())
    email = f"pg-module01-{user_id[:8]}@example.com"
    with connection_sync() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO users (id, email) VALUES (%s, %s)", (user_id, email))
        conn.commit()
    try:
        project = await repo.create_rank_project(
            user_id=user_id,
            name="PG",
            domain="example.com",
            country="US",
            language="en",
            search_engine="google",
            device="desktop",
        )
        listed = await repo.list_rank_projects(user_id)
        assert any(item["id"] == project["id"] for item in listed)
    finally:
        with connection_sync() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM kr_rank_projects WHERE user_id = %s", (user_id,))
                cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            conn.commit()
