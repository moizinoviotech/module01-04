"""SerpAPI Google search accepts any client query and never invents rows."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.shared_services.serpapi import (
    find_domain_ranking,
    normalize_serp_payload,
    search_google,
)


COFFEE_PAYLOAD = {
    "organic_results": [
        {
            "position": 1,
            "title": "Coffee - Example",
            "link": "https://coffee.example/beans",
            "displayed_link": "coffee.example/beans",
            "snippet": "Fresh coffee beans",
        },
        {
            "position": 2,
            "title": "Starbucks",
            "link": "https://www.starbucks.com/",
            "snippet": "Coffeehouse",
        },
    ],
    "related_questions": [{"question": "What is coffee?"}],
    "related_searches": [{"query": "coffee near me"}],
    "answer_box": {"title": "Coffee"},
    "search_information": {"total_results": 1000, "query_displayed": "Coffee"},
}


@pytest.mark.asyncio
async def test_search_without_key_stays_unavailable(monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "")
    monkeypatch.setenv("SERPAPI_API_KEY", "")
    payload = await search_google(
        "Coffee",
        location="Austin, Texas, United States",
        hl="en",
        gl="us",
        google_domain="google.com",
    )
    assert payload["status"] == "unavailable"
    assert payload["organic_results"] == []
    assert "api_key" not in payload["request_preview"]
    assert "q=Coffee" in payload["request_preview"]


@pytest.mark.asyncio
async def test_search_any_query_uses_serpapi(monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "test-key")
    monkeypatch.setenv("SERP_PROVIDER", "serpapi")
    captured = {}

    async def fake_fetch(params):
        captured.update(params)
        return COFFEE_PAYLOAD

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.fetch_serpapi",
        fake_fetch,
    )
    payload = await search_google(
        "best espresso machines",
        location="Austin, Texas, United States",
        hl="en",
        gl="us",
        google_domain="google.com",
        device="desktop",
    )
    assert captured["q"] == "best espresso machines"
    assert captured["location"] == "Austin, Texas, United States"
    assert captured["hl"] == "en"
    assert captured["gl"] == "us"
    assert captured["google_domain"] == "google.com"
    assert captured["api_key"] == "test-key"
    assert payload["status"] == "available"
    assert payload["organic_results"][0]["url"] == "https://coffee.example/beans"
    assert "featured_snippet" in payload["features"]
    assert "api_key" not in payload


def test_normalize_and_domain_match():
    normalized = normalize_serp_payload(
        COFFEE_PAYLOAD,
        {"q": "Coffee", "location": "Austin, Texas, United States", "hl": "en", "gl": "us", "google_domain": "google.com"},
    )
    match = find_domain_ranking(normalized["organic_results"], "www.coffee.example")
    assert match["position"] == 1
    assert find_domain_ranking(normalized["organic_results"], "mastercard.com") is None


def test_serp_search_endpoint_accepts_any_query(client, monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "")
    monkeypatch.setenv("SERPAPI_API_KEY", "")
    response = client.get(
        "/api/module-01/serp/search",
        params={
            "q": "Coffee",
            "location": "Austin, Texas, United States",
            "hl": "en",
            "gl": "us",
            "google_domain": "google.com",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == "Coffee"
    assert payload["status"] == "unavailable"
    assert payload["organic_results"] == []

    other = client.post("/api/module-01/serp/search", json={"q": "visa prepaid cards", "gl": "us", "hl": "en"})
    assert other.status_code == 200
    assert other.json()["query"] == "visa prepaid cards"


def test_rank_tracker_uses_serpapi_positions(client, monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "test-key")
    monkeypatch.setenv("SERP_PROVIDER", "serpapi")

    async def fake_fetch(params):
        assert params["q"] == "coffee beans"
        assert "api_key" in params
        return {
            "organic_results": [
                {"position": 3, "title": "Coffee", "link": "https://coffee.example/beans", "snippet": "Beans"}
            ]
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.fetch_serpapi",
        fake_fetch,
    )
    headers = {"Authorization": f"Bearer {client.post('/api/module-01/session', json={'email': 'serp@example.com'}).json()['access_token']}"}
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "country": "US", "city": "Austin", "language": "en", "device": "desktop"},
        headers=headers,
    ).json()["id"]
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked.status_code == 200
    assert checked.json()["status"] == "ok"
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers).json()
    row = reports["current_ranking_report"][0]
    assert row["keyword"] == "coffee beans"
    assert row["position"] == 3
    assert row["position_status"] == "ranked"
    assert row["ranking_url"] == "https://coffee.example/beans"
