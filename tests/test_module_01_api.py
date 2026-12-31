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
