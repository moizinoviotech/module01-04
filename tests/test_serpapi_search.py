"""SerpAPI Google search accepts any client query and never invents rows."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.shared_services.serpapi import (
    choose_canonical_location,
    find_domain_ranking,
    find_maps_ranking,
    maps_ll,
    normalize_maps_local_results,
    normalize_serp_payload,
    resolve_search_location,
    search_google,
    search_google_maps,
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
    from modules.module_01_keyword_research.shared_services.serpapi import find_all_domain_rankings

    normalized = normalize_serp_payload(
        COFFEE_PAYLOAD,
        {"q": "Coffee", "location": "Austin, Texas, United States", "hl": "en", "gl": "us", "google_domain": "google.com"},
    )
    match = find_domain_ranking(normalized["organic_results"], "www.coffee.example")
    assert match["position"] == 1
    assert find_domain_ranking(normalized["organic_results"], "mastercard.com") is None
    hits = find_all_domain_rankings(normalized["organic_results"], "coffee.example")
    assert len(hits) == 1
    assert hits[0]["url"] == "https://coffee.example/beans"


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
                {"position": 3, "title": "Coffee", "link": "https://coffee.example/beans", "snippet": "Beans"},
                {"position": 5, "title": "Tea", "link": "https://tea.example/leaves", "snippet": "Leaves"},
            ],
            "answer_box": {"title": "Coffee beans"},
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
    competitor = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/competitors",
        json={"domain": "tea.example"},
        headers=headers,
    )
    assert competitor.status_code == 200
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["status"] == "ok"
    assert payload["checked"] == 1
    assert {row["domain"] for row in payload["results"]} == {"coffee.example", "tea.example"}
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers).json()
    row = reports["current_ranking_report"][0]
    assert row["keyword"] == "coffee beans"
    assert row["position"] == 3
    assert row["position_status"] == "ranked"
    assert row["ranking_url"] == "https://coffee.example/beans"
    assert row["competitors"][0]["domain"] == "tea.example"
    assert row["competitors"][0]["position"] == 5
    assert row["competitors"][0]["ranking_url"] == "https://tea.example/leaves"
    assert "featured_snippet" in (row["serp_features"] or [])
    assert len(reports["competitor_comparison_report"]) == 2


def test_choose_canonical_location_prefers_city_in_country():
    rows = [
        {"name": "Miami", "canonical_name": "Miami,Florida,United States", "country_code": "US", "target_type": "City"},
        {"name": "Miami", "canonical_name": "Miami,Manitoba,Canada", "country_code": "CA", "target_type": "City"},
    ]
    assert choose_canonical_location(rows, city="Miami", country="US") == "Miami,Florida,United States"


@pytest.mark.asyncio
async def test_unsupported_city_falls_back_to_country(monkeypatch):
    monkeypatch.setenv("SERP_LOCATION_LOOKUP", "1")

    async def fake_lookup(query, limit=8):
        text = (query or "").lower()
        if "maimi" in text:
            return []
        if "united states" in text:
            return [{"name": "United States", "canonical_name": "United States", "country_code": "US", "target_type": "Country"}]
        if "miami" in text:
            return [{"name": "Miami", "canonical_name": "Miami,Florida,United States", "country_code": "US", "target_type": "City"}]
        return []

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.lookup_locations",
        fake_lookup,
    )
    miami = await resolve_search_location(city="Miami", country="US")
    assert miami["location"] == "Miami,Florida,United States"
    assert miami["warning"] is None
    fallback = await resolve_search_location(city="maimi", country="US")
    assert fallback["location"] == "United States"
    assert "maimi" in (fallback["warning"] or "")
    assert fallback["resolved"] is False


MAPS_PAYLOAD = {
    "local_results": [
        {
            "position": 1,
            "title": "Joe's Pizza Broadway",
            "website": "http://joespizzanyc.com/",
            "address": "1435 Broadway, New York, NY 10018",
        },
        {
            "position": 2,
            "title": "Little Italy Pizza",
            "website": "https://www.littleitalypizza.com/",
            "address": "2 E 33rd St, New York, NY 10016",
        },
    ]
}


@pytest.mark.asyncio
async def test_google_maps_search_without_key_stays_unavailable(monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "")
    monkeypatch.setenv("SERPAPI_API_KEY", "")
    monkeypatch.setenv("MAPS_RANK_API_KEY", "")
    payload = await search_google_maps(
        "pizza",
        latitude=40.7455096,
        longitude=-74.0083012,
    )
    assert payload["status"] == "unavailable"
    assert payload["local_results"] == []
    assert payload["ll"] == maps_ll(40.7455096, -74.0083012)
    assert "engine=google_maps" in payload["request_preview"]
    assert "api_key" not in payload["request_preview"]


@pytest.mark.asyncio
async def test_google_maps_search_uses_serpapi_engine(monkeypatch):
    monkeypatch.setenv("SERP_API_KEY", "test-key")
    monkeypatch.setenv("SERP_PROVIDER", "serpapi")
    captured = {}

    async def fake_fetch(params):
        captured.update(params)
        return MAPS_PAYLOAD

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.fetch_serpapi",
        fake_fetch,
    )
    payload = await search_google_maps(
        "pizza",
        latitude=40.7455096,
        longitude=-74.0083012,
    )
    assert captured["engine"] == "google_maps"
    assert captured["q"] == "pizza"
    assert captured["type"] == "search"
    assert captured["ll"] == "@40.7455096,-74.0083012,15.1z"
    assert captured["api_key"] == "test-key"
    assert payload["status"] == "available"
    assert payload["local_results"][1]["position"] == 2
    match = find_maps_ranking(payload["local_results"], domain="www.littleitalypizza.com")
    assert match["position"] == 2
    assert find_maps_ranking(payload["local_results"], domain="coffee.example") is None
    named = find_maps_ranking(normalize_maps_local_results(MAPS_PAYLOAD), business_name="Joe's Pizza Broadway")
    assert named["position"] == 1


@pytest.mark.asyncio
async def test_fetch_serpapi_retries_transient_errors(monkeypatch):
    from modules.module_01_keyword_research.shared_services.serpapi import fetch_serpapi

    attempts = {"n": 0}

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, *args, **kwargs):
            del args, kwargs
            attempts["n"] += 1
            if attempts["n"] < 3:
                return FakeResponse(502, {"error": "bad gateway"})
            return FakeResponse(200, {"organic_results": []})

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.httpx.AsyncClient",
        lambda **kwargs: FakeClient(),
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.asyncio.sleep",
        no_sleep,
    )
    payload = await fetch_serpapi({"engine": "google", "q": "coffee", "api_key": "test-key"})
    assert attempts["n"] == 3
    assert payload["organic_results"] == []
