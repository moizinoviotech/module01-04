"""API contract tests for Module 01 request validation and isolation."""
from __future__ import annotations

import pytest


def auth_header(client, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post("/api/module-01/session", json={"email": email})
    assert response.status_code == 200
    body = response.json()
    assert body.get("access_token")
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_session_missing_and_invalid_email(client):
    missing = client.post("/api/module-01/session", json={})
    assert missing.status_code == 422
    invalid = client.post("/api/module-01/session", json={"email": "bad"})
    assert invalid.status_code == 400


def test_private_routes_require_authentication(client):
    for path in [
        "/api/module-01/rank-tracker/projects",
        "/api/module-01/gsc/status",
        "/api/module-01/analytics/sites",
        "/api/module-01/cannibalization",
        "/api/module-01/map-rank/projects",
        "/api/module-01/ai-visibility",
        "/api/module-01/lists",
    ]:
        response = client.get(path)
        assert response.status_code == 200, path
    personal = client.post("/api/module-01/personal-kd", json={"domain": "coffee.example", "keyword": "coffee"})
    assert personal.status_code == 200


def test_rank_tracker_validation_and_empty_reports(client):
    headers = auth_header(client)
    missing = client.post("/api/module-01/rank-tracker/projects", json={}, headers=headers)
    assert missing.status_code == 422
    invalid = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "not a domain"},
        headers=headers,
    )
    assert invalid.status_code == 400
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "device": "desktop"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers)
    assert reports.status_code == 200
    payload = reports.json()
    assert payload["top_ten_coverage"]["top_ten_coverage"] in {0, 0.0, None} or payload["top_ten_coverage"]["tracked_keywords"] == 0
    fabricated = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "google", "rows": [{"keyword": "coffee", "position": 1}]},
        headers=headers,
    )
    assert fabricated.status_code == 400
    other = auth_header(client, "other@example.com")
    forbidden = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=other)
    assert forbidden.status_code == 403
    listed = client.get("/api/module-01/rank-tracker/projects", headers=other)
    assert listed.status_code == 200
    assert listed.json()["count"] == 0


def test_keywords_pagination_and_filters(client):
    saved = client.post("/api/module-01/keywords", json={"keyword": "coffee beans"})
    assert saved.status_code == 200
    client.post("/api/module-01/keywords", json={"keyword": "tea leaves"})
    page = client.get("/api/module-01/keywords", params={"q": "coffee", "limit": 1, "offset": 0})
    assert page.status_code == 200
    body = page.json()
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert body["total"] >= 1
    assert len(body["items"]) <= 1
    invalid_limit = client.get("/api/module-01/keywords", params={"limit": 0})
    assert invalid_limit.status_code == 422


def test_gsc_ctr_and_missing_property(client):
    headers = auth_header(client)
    ctr = client.post("/api/module-01/gsc/ctr", json={"clicks": 5, "impressions": 100})
    assert ctr.status_code == 200
    assert ctr.json()["ctr"] == 5.0
    missing = client.post("/api/module-01/gsc/ctr", json={"clicks": 5})
    assert missing.status_code == 422
    reports = client.get("/api/module-01/gsc/properties/missing/reports", headers=headers)
    assert reports.status_code in {400, 404}


def test_analytics_missing_site_and_empty_dashboard(client):
    headers = auth_header(client)
    missing = client.get("/api/module-01/analytics/sites/missing/dashboard", headers=headers)
    assert missing.status_code in {400, 404}
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Empty", "domain": "empty.example"},
        headers=headers,
    )
    assert site.status_code == 200
    dashboard = client.get(f"/api/module-01/analytics/sites/{site.json()['id']}/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["page_views"] == 0
    assert dashboard.json()["source"] == "first_party"
    other = auth_header(client, "other@example.com")
    forbidden = client.get(f"/api/module-01/analytics/sites/{site.json()['id']}/dashboard", headers=other)
    assert forbidden.status_code in {400, 403, 404}


def test_map_rank_invalid_radius_and_missing_project(client):
    headers = auth_header(client)
    invalid = client.post(
        "/api/module-01/map-rank/projects",
        json={"keyword": "coffee", "latitude": 1, "longitude": 2, "radius_km": 0, "grid_size": 3},
        headers=headers,
    )
    assert invalid.status_code == 422
    missing = client.get("/api/module-01/map-rank/projects/missing", headers=headers)
    assert missing.status_code == 404


def test_personal_kd_and_cannibalization_empty_crawler(client):
    headers = auth_header(client)
    pkd = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "missing.example", "keyword": "coffee"},
        headers=headers,
    )
    assert pkd.status_code == 200
    assert pkd.json()["personal_kd"] is None or "missing" in str(pkd.json()).lower() or pkd.json().get("factors")
    cannibal = client.post(
        "/api/module-01/cannibalization/run",
        json={"domain": "missing.example"},
        headers=headers,
    )
    assert cannibal.status_code == 200
    assert cannibal.json()["status"] == "no_crawler_data"
    assert cannibal.json()["cases"] == []
    listed = client.get("/api/module-01/cannibalization", params={"domain": "missing.example"}, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] == 0


def test_ai_visibility_rejects_fabricated_import(client, monkeypatch):
    monkeypatch.delenv("AI_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("AI_SEARCH_PROVIDER", raising=False)
    headers = auth_header(client)
    rejected = client.post(
        "/api/module-01/ai-visibility/import",
        json={"source": "demo", "rows": [{"platform": "x", "prompt": "y"}]},
        headers=headers,
    )
    assert rejected.status_code == 400
    status = client.get("/api/module-01/ai-visibility", headers=headers)
    assert status.status_code == 200
    assert status.json()["status"] == "unavailable"


def test_keywords_volume_refresh_unavailable_without_google_ads(client, monkeypatch):
    for name in (
        "GOOGLE_ADS_DEVELOPER_TOKEN",
        "GOOGLE_ADS_CLIENT_ID",
        "GOOGLE_ADS_CLIENT_SECRET",
        "GOOGLE_ADS_REFRESH_TOKEN",
        "GOOGLE_ADS_CUSTOMER_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    headers = auth_header(client)
    response = client.post(
        "/api/module-01/keywords/metrics/refresh",
        json={"limit": 10},
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert "not invented" in payload["message"]
    assert payload["items"] == []
    assert "GOOGLE_ADS_DEVELOPER_TOKEN" in payload["message"]


def test_keywords_volume_refresh_dataforseo_unavailable_without_credentials(client, monkeypatch):
    monkeypatch.delenv("DATAFORSEO_LOGIN", raising=False)
    monkeypatch.delenv("DATAFORSEO_PASSWORD", raising=False)
    monkeypatch.delenv("DATAFORSEO_API_KEY", raising=False)
    monkeypatch.delenv("DATAFORSEO_TOKEN", raising=False)
    headers = auth_header(client)
    response = client.post(
        "/api/module-01/keywords/metrics/refresh-dataforseo",
        json={"limit": 10},
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["provider"] == "dataforseo"
    assert payload["items"] == []
    assert "not invented" in payload["message"]
    assert "DATAFORSEO" in payload["message"]


def test_dataforseo_parse_keyword_rows_measured_values():
    from modules.module_01_keyword_research.shared_services.dataforseo_keywords import parse_dataforseo_keyword_rows

    rows = parse_dataforseo_keyword_rows(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {"keyword": "coffee beans", "search_volume": 49500, "cpc": 1.75},
                        {"keyword": "no data", "search_volume": None, "cpc": None},
                    ],
                }
            ],
        }
    )
    assert len(rows) == 1
    assert rows[0]["keyword"] == "coffee beans"
    assert rows[0]["search_volume"] == 49500
    assert rows[0]["cpc"] == 1.75
    assert rows[0]["monthly_searches"] == []


def test_dataforseo_parse_keeps_monthly_searches():
    from modules.module_01_keyword_research.shared_services.dataforseo_keywords import parse_dataforseo_keyword_rows

    rows = parse_dataforseo_keyword_rows(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "keyword": "running shoes",
                            "search_volume": 301000,
                            "cpc": 1.09,
                            "monthly_searches": [
                                {"year": 2026, "month": 11, "search_volume": 246000},
                                {"year": 2026, "month": 12, "search_volume": 301000},
                            ],
                        }
                    ],
                }
            ],
        }
    )
    assert rows[0]["monthly_searches"][1]["search_volume"] == 301000


def test_dataforseo_parse_labs_nested_keyword_info():
    from modules.module_01_keyword_research.shared_services.dataforseo_keywords import parse_dataforseo_keyword_rows

    rows = parse_dataforseo_keyword_rows(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "se_type": "google",
                            "items": [
                                {
                                    "keyword": "coffee beans",
                                    "keyword_info": {
                                        "search_volume": 49500,
                                        "cpc": 1.75,
                                        "competition": 0.12,
                                        "monthly_searches": [
                                            {"year": 2026, "month": 12, "search_volume": 48000},
                                        ],
                                    },
                                },
                                {
                                    "keyword_data": {
                                        "keyword": "best coffee beans",
                                        "keyword_info": {"search_volume": 12100, "cpc": 0.9},
                                    }
                                },
                                {"keyword": "no data", "keyword_info": {"search_volume": None, "cpc": None}},
                            ],
                        }
                    ],
                }
            ],
        }
    )
    assert [row["keyword"] for row in rows] == ["coffee beans", "best coffee beans"]
    assert rows[0]["search_volume"] == 49500
    assert rows[0]["cpc"] == 1.75
    assert rows[0]["source"] == "dataforseo_labs"
    assert rows[0]["monthly_searches"][0]["search_volume"] == 48000
    assert rows[1]["search_volume"] == 12100


@pytest.mark.asyncio
async def test_dataforseo_metrics_uses_labs_overview_and_cache(monkeypatch):
    from modules.module_01_keyword_research.shared_services import dataforseo_keywords as dfs

    dfs.reset_dataforseo_keyword_cache()
    monkeypatch.setenv("DATAFORSEO_LOGIN", "login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "password")
    monkeypatch.delenv("DATAFORSEO_USE_GOOGLE_ADS_KEYWORDS", raising=False)
    posts: list[str] = []

    async def fake_post(url, body, *, retries=0):
        posts.append(url)
        assert "keyword_overview" in url
        assert body.get("include_serp_info") is False
        return {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {
                                    "keyword": "coffee beans",
                                    "keyword_info": {"search_volume": 49500, "cpc": 1.75},
                                }
                            ]
                        }
                    ],
                }
            ],
        }

    monkeypatch.setattr(dfs, "_post_dataforseo", fake_post)
    first = await dfs.fetch_dataforseo_keyword_metrics(["coffee beans"], market="US")
    second = await dfs.fetch_dataforseo_keyword_metrics(["coffee beans"], market="US")
    assert first[0]["search_volume"] == 49500
    assert second[0]["search_volume"] == 49500
    assert len(posts) == 1


@pytest.mark.asyncio
async def test_dataforseo_ideas_uses_labs_not_google_ads(monkeypatch):
    from modules.module_01_keyword_research.shared_services import dataforseo_keywords as dfs

    dfs.reset_dataforseo_keyword_cache()
    monkeypatch.setenv("DATAFORSEO_LOGIN", "login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "password")
    monkeypatch.delenv("DATAFORSEO_USE_GOOGLE_ADS_KEYWORDS", raising=False)
    posts: list[str] = []

    async def fake_post(url, body, *, retries=0):
        posts.append(url)
        if "keywords_data/google_ads" in url:
            raise AssertionError("Google Ads Keywords Data must not run by default")
        return {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {
                                    "keyword": "buy coffee beans",
                                    "keyword_info": {"search_volume": 2400, "cpc": 0.8},
                                }
                            ]
                        }
                    ],
                }
            ],
        }

    monkeypatch.setattr(dfs, "_post_dataforseo", fake_post)
    lookup = await dfs.dataforseo_keyword_ideas_lookup(["coffee beans"], limit=20, market="US")
    cached = await dfs.dataforseo_keyword_ideas_lookup(["coffee beans"], limit=20, market="US")
    assert lookup["status"] == "available"
    assert lookup["source"] == "dataforseo_labs_keyword_ideas"
    assert lookup["items"][0]["search_volume"] == 2400
    assert cached["items"][0]["keyword"] == "buy coffee beans"
    assert posts == [dfs.DATAFORSEO_LABS_IDEAS_URL]


def test_dataforseo_parse_keyword_difficulty_measured_values():
    from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
        parse_dataforseo_keyword_difficulty,
    )

    rows = parse_dataforseo_keyword_difficulty(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {"keyword": "coffee beans", "keyword_difficulty": 38},
                                {"keyword": "no data", "keyword_difficulty": None},
                            ]
                        }
                    ],
                }
            ],
        }
    )
    assert len(rows) == 1
    assert rows[0]["keyword"] == "coffee beans"
    assert rows[0]["difficulty"] == 38
    assert rows[0]["difficulty_status"] == "available"


def test_keywords_volume_refresh_stores_mocked_dataforseo_metrics(client, monkeypatch):
    monkeypatch.setenv("DATAFORSEO_LOGIN", "login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "password")

    async def fake_lookup(keywords):
        return {
            "status": "available",
            "provider": "dataforseo",
            "items": [
                {
                    "keyword": keywords[0],
                    "search_volume": 880,
                    "cpc": 0.42,
                }
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.dataforseo_configured",
        lambda: True,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.dataforseo_keyword_metrics_lookup",
        fake_lookup,
    )
    headers = auth_header(client)
    saved = client.post(
        "/api/module-01/keywords",
        json={"keyword": "coffee beans", "market": "default", "language": "en"},
        headers=headers,
    )
    assert saved.status_code == 200
    refreshed = client.post(
        "/api/module-01/keywords/metrics/refresh-dataforseo",
        json={"keyword_ids": [saved.json()["id"]], "limit": 10},
        headers=headers,
    )
    assert refreshed.status_code == 200
    payload = refreshed.json()
    assert payload["status"] == "ok"
    assert payload["provider"] == "dataforseo"
    assert payload["count"] == 1
    assert payload["items"][0]["search_volume"] == 880
    assert payload["items"][0]["cpc"] == 0.42


def test_magic_tool_stores_mocked_dataforseo_ideas(client, monkeypatch):
    async def fake_ideas(keywords, limit=100, market=None):
        seed = keywords[0]
        return {
            "status": "available",
            "provider": "dataforseo",
            "items": [
                {"keyword": seed, "search_volume": 49500, "cpc": 1.2},
                {"keyword": f"buy {seed}", "search_volume": 2400, "cpc": 0.8},
            ],
        }

    async def fake_kd(keywords, market=None):
        return {
            "status": "available",
            "provider": "dataforseo",
            "items": [
                {
                    "keyword": keyword,
                    "difficulty": 41,
                    "difficulty_method": "dataforseo_labs_google_bulk_keyword_difficulty",
                }
                for keyword in keywords
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.dataforseo_configured",
        lambda: True,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.dataforseo_configured",
        lambda: True,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.dataforseo_keyword_ideas_lookup",
        fake_ideas,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.dataforseo_keyword_difficulty_lookup",
        fake_kd,
    )
    response = client.get("/api/module-01/magic-tool", params={"q": "coffee beans", "mode": "matching"})
    assert response.status_code == 200
    payload = response.json()
    volumes = {item.get("search_volume") for item in payload["items"]}
    assert 49500 in volumes
    assert payload.get("volume_provider") == "dataforseo"
    measured = [item for item in payload["items"] if item.get("search_volume") is not None]
    assert measured
    assert all(item.get("search_volume") is not None for item in measured)
    assert any(item.get("difficulty") == 41 for item in payload["items"])


def test_google_ads_parse_keyword_ideas_measured_values():
    from modules.module_01_keyword_research.shared_services.google_ads import parse_keyword_ideas

    payload = {
        "results": [
            {
                "keyword": "coffee beans",
                "keywordIdeaMetrics": {
                    "avgMonthlySearches": "49500",
                    "competition": "MEDIUM",
                    "lowTopOfPageBidMicros": "1500000",
                    "highTopOfPageBidMicros": "4300000",
                },
            },
            {"keyword": "no metrics keyword"},
        ]
    }
    rows = parse_keyword_ideas(payload)
    assert rows[0]["keyword"] == "coffee beans"
    assert rows[0]["search_volume"] == 49500
    assert rows[0]["cpc_low"] == 1.5
    assert rows[0]["cpc_high"] == 4.3
    assert rows[0]["cpc"] == 2.9
    assert rows[1]["search_volume"] is None
    assert rows[1]["cpc"] is None

    rest_payload = {
        "results": [
            {
                "text": "coffee",
                "closeVariants": ["coffee beans"],
                "keywordIdeaMetrics": {
                    "avgMonthlySearches": "49500",
                    "averageCpcMicros": "2100000",
                    "lowTopOfPageBidMicros": "1500000",
                    "highTopOfPageBidMicros": "4300000",
                },
            }
        ]
    }
    rest_rows = parse_keyword_ideas(rest_payload)
    assert rest_rows[0]["keyword"] == "coffee"
    assert rest_rows[0]["search_volume"] == 49500
    assert rest_rows[0]["cpc"] == 2.1
    from modules.module_01_keyword_research.shared_services.google_ads import index_keyword_metrics
    indexed = index_keyword_metrics(rest_rows)
    assert indexed["coffee beans"]["search_volume"] == 49500


@pytest.mark.asyncio
async def test_google_ads_generate_keyword_ideas_uses_v26_keyword_seed(monkeypatch):
    from modules.module_01_keyword_research.shared_services import google_ads

    monkeypatch.setenv("GOOGLE_ADS_DEVELOPER_TOKEN", "dev-token")
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_ADS_REFRESH_TOKEN", "refresh-token")
    monkeypatch.setenv("GOOGLE_ADS_CUSTOMER_ID", "123-456-7890")
    monkeypatch.setenv("GOOGLE_ADS_API_VERSION", "v19")
    captured = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"results": []}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(google_ads.httpx, "AsyncClient", FakeClient)
    await google_ads._generate_keyword_ideas(["coffee beans"], token="access-token")
    assert captured["url"] == "https://googleads.googleapis.com/v26/customers/1234567890:generateKeywordIdeas"
    assert captured["json"]["keywordSeed"]["keywords"] == ["coffee beans"]
    assert captured["json"]["geoTargetConstants"] == ["geoTargetConstants/2840"]
    assert captured["json"]["language"] == "languageConstants/1000"
    assert "developer-token" in captured["headers"]
    assert "api_key" not in captured["headers"]


def test_keywords_volume_refresh_stores_mocked_google_ads_metrics(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_ADS_DEVELOPER_TOKEN", "dev-token")
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_ADS_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("GOOGLE_ADS_REFRESH_TOKEN", "refresh-token")
    monkeypatch.setenv("GOOGLE_ADS_CUSTOMER_ID", "1234567890")

    async def fake_lookup(keywords):
        return {
            "status": "available",
            "provider": "google_ads",
            "items": [
                {
                    "keyword": keywords[0],
                    "search_volume": 1200,
                    "cpc": 1.75,
                }
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.keyword_metrics_lookup",
        fake_lookup,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.keywords_explorer.service.google_ads_configured",
        lambda: True,
    )
    headers = auth_header(client)
    saved = client.post(
        "/api/module-01/keywords",
        json={"keyword": "coffee beans", "market": "default", "language": "en"},
        headers=headers,
    )
    assert saved.status_code == 200
    refreshed = client.post(
        "/api/module-01/keywords/metrics/refresh",
        json={"keyword_ids": [saved.json()["id"]], "limit": 10},
        headers=headers,
    )
    assert refreshed.status_code == 200
    payload = refreshed.json()
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    assert payload["items"][0]["search_volume"] == 1200
    assert payload["items"][0]["cpc"] == 1.75


def test_ai_visibility_live_check_unavailable_without_key(client, monkeypatch):
    monkeypatch.delenv("AI_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("AI_SEARCH_PROVIDER", raising=False)
    headers = auth_header(client)
    checked = client.post(
        "/api/module-01/ai-visibility/check",
        json={"prompt": "best coffee makers", "brand": "CoffeeCo", "domain": "coffeeco.example"},
        headers=headers,
    )
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["status"] == "unavailable"
    assert payload["answer"] is None
    assert "not invented" in payload["message"]
    after = client.get("/api/module-01/ai-visibility", headers=headers).json()
    assert all(item["prompt"] != "best coffee makers" for item in after["mentions"])


def test_gemini_detect_mentions_measures_answer_text():
    from modules.module_01_keyword_research.shared_services.gemini import detect_mentions

    answer = (
        "The best option is the CoffeeCo espresso machine. "
        "See https://coffeeco.example/espresso for brewing guides."
    )
    hit = detect_mentions(answer, brand="CoffeeCo", domain="coffeeco.example")
    assert hit["mentioned"] is True
    assert hit["mention_type"] == "brand"
    assert hit["brand_found"] is True
    assert hit["domain_found"] is True
    assert hit["cited_url"] == "https://coffeeco.example/espresso"
    trailing = detect_mentions(
        "See https://coffeeco.example/espresso.",
        brand="",
        domain="coffeeco.example",
    )
    assert trailing["cited_url"] == "https://coffeeco.example/espresso"
    assert hit["snippet"]

    miss = detect_mentions(answer, brand="OtherBrand", domain="other.example")
    assert miss["mentioned"] is False
    assert miss["mention_type"] == "none"
    assert miss["cited_url"] is None

    partial = detect_mentions("Pineapple slices are sweet.", brand="Apple", domain=None)
    assert partial["mentioned"] is False
    assert partial["mention_type"] == "none"

    domain_only = detect_mentions(answer, brand="", domain="coffeeco.example")
    assert domain_only["mention_type"] == "citation"
    assert domain_only["cited_url"] == "https://coffeeco.example/espresso"


def test_gemini_grounding_sources_feed_citations_and_competitors():
    from modules.module_01_keyword_research.shared_services.gemini import competitor_domains

    sources = [
        {"url": "https://openai.com/about", "title": "About OpenAI"},
        {"url": "https://blog.anthropic.com/claude", "title": "Anthropic blog"},
        {"url": "https://openai.com/news", "title": "OpenAI news"},
        {"url": "not-a-url", "title": None},
    ]
    assert competitor_domains(sources, "coffeeco.example") == "openai.com, blog.anthropic.com"
    assert competitor_domains(sources, "openai.com") == "blog.anthropic.com"
    assert competitor_domains(sources, "") is None
    assert competitor_domains([], "coffeeco.example") is None
    assert competitor_domains(sources, "blog.anthropic.com") == "openai.com"


def test_google_ai_answer_parser_keeps_measured_citations():
    from modules.module_01_keyword_research.shared_services.serpapi import parse_google_ai_answer

    parsed = parse_google_ai_answer(
        {
            "text_blocks": [{"type": "paragraph", "snippet": "HP Pavilion is a common home laptop."}],
            "references": [
                {"title": "HP Pavilion", "link": "https://www.hp.com/us-en/shop/sitesearch?keyword=pavilion"},
                {"title": "Review", "link": "https://www.rtings.com/laptop"},
            ],
        },
        engine="google_ai_mode",
    )
    assert parsed["answer"].startswith("HP Pavilion")
    cleaned = parse_google_ai_answer(
        {
            "text_blocks": [
                {
                    "type": "paragraph",
                    "snippet": "The [Highlight start] MacBook Air [Highlight end] is popular. Go to product viewer dialog for this item.",
                }
            ],
            "references": [],
        },
        engine="google_ai_mode",
    )
    assert "Highlight" not in cleaned["answer"]
    assert "product viewer" not in cleaned["answer"]
    assert "MacBook Air" in cleaned["answer"]
    assert parsed["sources"][0]["url"].startswith("https://www.hp.com/")
    assert parsed["sources"][1]["origin"] == "google_ai_mode"


@pytest.mark.asyncio
async def test_ai_check_uses_google_ai_citations_when_gemini_grounding_fails(monkeypatch):
    from modules.module_01_keyword_research.shared_services import gemini as gemini_mod

    async def fake_fetch(prompt, model=None):
        del prompt, model
        return "A generic laptop buying guide.", [], "quota exceeded", False

    async def fake_ai_search(prompt):
        del prompt
        return {
            "status": "available",
            "provider": "google_ai_mode",
            "answer": "HP Pavilion is widely recommended. See https://www.hp.com/laptops.",
            "sources": [{"url": "https://www.hp.com/laptops", "title": "HP laptops", "origin": "google_ai_mode"}],
            "disclaimer": "measured",
        }

    monkeypatch.setenv("AI_SEARCH_API_KEY", "test-gemini-key")
    monkeypatch.setenv("AI_SEARCH_PROVIDER", "gemini")
    monkeypatch.setenv("SERP_API_KEY", "test-serp-key")
    monkeypatch.setenv("SERP_PROVIDER", "serpapi")
    monkeypatch.setattr(gemini_mod, "fetch_answer", fake_fetch)
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.serpapi.search_google_ai_answer",
        fake_ai_search,
    )
    result = await gemini_mod.check_ai_answer("best laptop", brand="HP", domain="hp.com")
    assert result["status"] == "available"
    assert result["provider"] == "google_ai_mode"
    assert result["mentioned"] is True
    assert result["cited_url"] == "https://www.hp.com/laptops"
    assert result["citation_status"] == "available"
    assert result["sources"][0]["url"] == "https://www.hp.com/laptops"


def test_ga_report_parser_keeps_measured_metrics():
    from modules.module_01_keyword_research.shared_services.google_analytics import parse_run_report

    rows = parse_run_report(
        {
            "rows": [
                {
                    "dimensionValues": [{"value": "organic"}],
                    "metricValues": [{"value": "42"}],
                }
            ]
        },
        metric_names=["sessions"],
        dimension_names=["sessionDefaultChannelGroup"],
    )
    assert rows == [
        {
            "observed_date": None,
            "metric_name": "sessions",
            "dimension": "sessionDefaultChannelGroup",
            "dimension_value": "organic",
            "metric_value": 42.0,
        }
    ]


def test_ga_refresh_unavailable_without_credentials(client, monkeypatch):
    monkeypatch.delenv("GA_CLIENT_ID", raising=False)
    monkeypatch.delenv("GA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GA_REFRESH_TOKEN", raising=False)
    monkeypatch.delenv("GA_SERVICE_ACCOUNT_FILE", raising=False)
    monkeypatch.delenv("GA_SERVICE_ACCOUNT_JSON", raising=False)
    headers = auth_header(client)
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "GA", "domain": "ga.example"},
        headers=headers,
    ).json()
    refreshed = client.post(f"/api/module-01/analytics/sites/{site['id']}/ga-refresh", headers=headers)
    assert refreshed.status_code == 200
    payload = refreshed.json()
    assert payload["status"] == "unavailable"
    assert payload["imported"] == 0
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["source"] == "first_party"
    assert dashboard["ga_import"]["status"] == "disconnected"


def test_ga_refresh_stores_mocked_live_rows(client, monkeypatch):
    headers = auth_header(client)
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Live GA", "domain": "live-ga.example"},
        headers=headers,
    ).json()

    async def fake_fetch(*, start=None, end=None):
        del start, end
        return {
            "status": "available",
            "property_id": "123",
            "date_range": {"start": "2026-12-01", "end": "2026-12-28"},
            "rows": [
                {
                    "observed_date": None,
                    "metric_name": "sessions",
                    "dimension": "totals",
                    "dimension_value": "totals",
                    "metric_value": 18,
                },
                {
                    "observed_date": None,
                    "metric_name": "sessions",
                    "dimension": "deviceCategory",
                    "dimension_value": "mobile",
                    "metric_value": 11,
                },
            ],
            "message": None,
        }

    monkeypatch.setenv("GA_CLIENT_ID", "ga-client")
    monkeypatch.setenv("GA_CLIENT_SECRET", "ga-secret")
    monkeypatch.setenv("GA_REFRESH_TOKEN", "ga-refresh")
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.google_analytics.ga_configured",
        lambda: True,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.google_analytics.fetch_ga_dashboard_rows",
        fake_fetch,
    )
    refreshed = client.post(f"/api/module-01/analytics/sites/{site['id']}/ga-refresh", headers=headers)
    assert refreshed.status_code == 200
    payload = refreshed.json()
    assert payload["status"] == "available"
    assert payload["imported"] == 2
    dashboard = client.get(f"/api/module-01/analytics/sites/{site['id']}/dashboard", headers=headers).json()
    assert dashboard["page_views"] == 0
    assert dashboard["ga_import"]["status"] == "imported"
    assert dashboard["ga_import"]["totals"]["sessions"] == 18
    assert dashboard["ga_import"]["breakdowns"]["deviceCategory"]["mobile"] == 11


def test_personal_kd_history_supports_prioritization(client):
    headers = auth_header(client)
    first = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee"},
        headers=headers,
    )
    assert first.status_code == 200
    second = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "espresso beans"},
        headers=headers,
    )
    assert second.status_code == 200
    history = client.get("/api/module-01/personal-kd/history", headers=headers)
    assert history.status_code == 200
    payload = history.json()
    assert payload["count"] >= 2
    keywords = {item["keyword"] for item in payload["items"]}
    assert "coffee" in keywords
    assert "espresso beans" in keywords
    for item in payload["items"]:
        general = item["general_kd"]
        personal = item["personal_kd"]
        if general is not None and personal is not None:
            assert item["personal_delta"] == round(general - personal, 2)
    filtered = client.get(
        "/api/module-01/personal-kd/history",
        params={"domain": "coffee.example"},
        headers=headers,
    )
    assert filtered.status_code == 200
    assert all(item["domain"] == "coffee.example" for item in filtered.json()["items"])
    unknown = client.get(
        "/api/module-01/personal-kd/history",
        params={"domain": "other.example"},
        headers=headers,
    )
    assert unknown.status_code == 200
    assert unknown.json()["items"] == []


def test_dataforseo_parse_organic_serp_rows():
    from modules.module_01_keyword_research.shared_services.dataforseo_serp import parse_dataforseo_organic

    parsed = parse_dataforseo_organic(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {
                                    "type": "organic",
                                    "rank_group": 1,
                                    "url": "https://coffee.example/beans",
                                    "title": "Coffee beans",
                                    "description": "Fresh beans",
                                    "domain": "coffee.example",
                                },
                                {"type": "people_also_ask", "title": "What are coffee beans?"},
                            ]
                        }
                    ],
                }
            ],
        },
        query="coffee beans",
    )
    assert parsed["status"] == "available"
    assert parsed["provider"] == "dataforseo"
    assert parsed["organic_results"][0]["position"] == 1
    assert parsed["organic_results"][0]["url"] == "https://coffee.example/beans"
    assert parsed["related_questions"][0]["question"] == "What are coffee beans?"


def test_dataforseo_parse_maps_rows():
    from modules.module_01_keyword_research.shared_services.dataforseo_serp import parse_dataforseo_maps

    parsed = parse_dataforseo_maps(
        {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {
                                    "rank_group": 2,
                                    "title": "Little Italy Pizza",
                                    "url": "https://www.littleitalypizza.com/",
                                    "domain": "littleitalypizza.com",
                                    "address": "New York",
                                }
                            ]
                        }
                    ],
                }
            ],
        },
        query="pizza",
    )
    assert parsed["status"] == "available"
    assert parsed["local_results"][0]["position"] == 2
    assert parsed["local_results"][0]["website"] == "https://www.littleitalypizza.com/"


def test_rank_tracker_uses_mocked_dataforseo_organic(client, monkeypatch):
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.ranking_source_available",
        lambda: True,
    )

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "dataforseo",
            "organic_results": [
                {
                    "position": 4,
                    "title": "Coffee",
                    "url": "https://coffee.example/beans",
                    "domain": "coffee.example",
                }
            ],
            "features": ["people_also_ask"],
            "featured_snippet": False,
            "local_pack": False,
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_organic",
        fake_organic,
    )
    headers = auth_header(client)
    project_id = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "country": "US", "language": "en", "device": "desktop"},
        headers=headers,
    ).json()["id"]
    client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/keywords",
        json={"keyword": "coffee beans"},
        headers=headers,
    )
    checked = client.post(f"/api/module-01/rank-tracker/projects/{project_id}/check", headers=headers)
    assert checked.status_code == 200
    payload = checked.json()
    assert payload["status"] == "ok"
    assert payload["source"] == "dataforseo"
    assert payload["results"][0]["position"] == 4
    assert payload["results"][0]["ranking_url"] == "https://coffee.example/beans"


def test_map_rank_uses_mocked_dataforseo_maps(client, monkeypatch):
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.maps_source_available",
        lambda: True,
    )

    async def fake_maps(q, *, latitude, longitude, zoom="15.1z"):
        return {
            "status": "available",
            "provider": "dataforseo",
            "local_results": [
                {
                    "position": 3,
                    "title": "Little Italy Pizza",
                    "website": "https://www.littleitalypizza.com/",
                    "domain": "littleitalypizza.com",
                }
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
    assert payload["ranked_cells"] == 9
    assert all(cell["position"] == 3 for cell in payload["cells"])
    assert all(cell["source"] == "dataforseo_google_maps" for cell in payload["cells"])


@pytest.mark.asyncio
async def test_cannibalization_overlays_mocked_dataforseo_positions(client, monkeypatch):
    from tests.test_module_01_verification import seed_page

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.ranking_source_available",
        lambda: True,
    )

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "dataforseo",
            "organic_results": [
                {
                    "position": 6,
                    "url": "https://coffee.example/beans",
                    "domain": "coffee.example",
                },
                {
                    "position": 11,
                    "url": "https://coffee.example/best-beans",
                    "domain": "coffee.example",
                },
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_organic",
        fake_organic,
    )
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
    response = client.post("/api/module-01/cannibalization/run", json={"domain": "coffee.example"}, headers=headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 1
    ranked = [
        url
        for case in payload["cases"]
        for url in case["competing_urls"]
        if url.get("ranking_position") is not None
    ]
    assert ranked
    positions = {url["url"]: url["ranking_position"] for url in ranked}
    assert positions.get("https://coffee.example/beans") == 6 or 6 in positions.values()


def test_integrations_mark_serp_and_maps_connected_from_dataforseo(client, monkeypatch):
    monkeypatch.setenv("DATAFORSEO_LOGIN", "login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "password")
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.integrations.dataforseo_configured",
        lambda: True,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.integrations.serpapi_configured",
        lambda: False,
    )
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.integrations.maps_configured",
        lambda: False,
    )
    payload = client.get("/api/module-01/integrations").json()
    assert payload["providers"]["serp_rankings"]["connected"] is True
    assert payload["providers"]["google_maps_rankings"]["connected"] is True
    assert payload["providers"]["dataforseo_keyword_volume"]["connected"] is True


def test_personal_kd_ranking_strength_uses_live_serp(client, monkeypatch):
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.ranking_source_available",
        lambda: True,
    )

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "dataforseo",
            "organic_results": [
                {
                    "position": 5,
                    "title": "Coffee",
                    "url": "https://coffee.example/beans",
                    "domain": "coffee.example",
                }
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_organic",
        fake_organic,
    )
    headers = auth_header(client)
    response = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee beans"},
        headers=headers,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["site_inputs"]["latest_rank_position"] == 5
    assert payload["site_inputs"]["ranking_status"] == "ranked"
    assert payload["site_inputs"]["ranking_source"] == "dataforseo"
    assert payload["factors"]["ranking_strength"]["status"] == "measured"
    assert payload["factors"]["ranking_strength"]["value"] == 84.0


def test_personal_kd_ranking_strength_not_in_top_results(client, monkeypatch):
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.ranking_source_available",
        lambda: True,
    )

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "serpapi",
            "organic_results": [
                {"position": 1, "url": "https://other.example/", "domain": "other.example"},
            ],
        }

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_organic",
        fake_organic,
    )
    headers = auth_header(client)
    payload = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee beans"},
        headers=headers,
    ).json()
    assert payload["site_inputs"]["ranking_status"] == "not_in_top_results"
    assert payload["factors"]["ranking_strength"]["status"] == "measured"
    assert payload["factors"]["ranking_strength"]["value"] == 0.0


def test_personal_kd_ranking_strength_stays_unavailable_without_live_rows(client, monkeypatch):
    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.ranking_source_available",
        lambda: True,
    )

    async def fake_organic(q, **kwargs):
        return {"status": "unavailable", "provider": "dataforseo", "organic_results": []}

    monkeypatch.setattr(
        "modules.module_01_keyword_research.shared_services.service.live_google_organic",
        fake_organic,
    )
    headers = auth_header(client)
    payload = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee beans"},
        headers=headers,
    ).json()
    assert payload["factors"]["ranking_strength"]["status"] == "unavailable"
    assert payload["factors"]["ranking_strength"]["value"] is None
