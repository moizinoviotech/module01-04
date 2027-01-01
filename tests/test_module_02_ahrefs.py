"""Ahrefs Site Explorer endpoints. Scores stay empty unless the mocked API returns them."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def reset_ahrefs(monkeypatch):
    from modules.module_02_backlinks.ahrefs.client import reset_ahrefs_cache
    from modules.module_02_backlinks.dr_ur.repository import reset_rating_repository
    from modules.module_02_backlinks.dr_ur.service import reset_domain_url_rating_service
    from shared.crawler.store import reset_store

    monkeypatch.delenv("AHREFS_API_KEY", raising=False)
    monkeypatch.delenv("AHREFS_TOKEN", raising=False)
    monkeypatch.delenv("HREFS_API_KEY", raising=False)
    reset_ahrefs_cache()
    reset_store()
    reset_rating_repository()
    reset_domain_url_rating_service()
    yield
    reset_ahrefs_cache()
    reset_rating_repository()
    reset_domain_url_rating_service()


def test_ahrefs_status_disconnected_without_key(client):
    payload = client.get("/api/module-02/ahrefs/status").json()
    assert payload["connected"] is False
    assert "AHREFS_API_KEY" in payload["required_env"]


def test_ahrefs_domain_rating_stays_empty_without_key(client):
    payload = client.get("/api/module-02/ahrefs/domain-rating", params={"target": "hp.com"}).json()
    assert payload["status"] == "unavailable"
    assert payload["domain_rating"] is None if "domain_rating" in payload else True
    assert "not invented" in payload["message"]


def test_ahrefs_domain_rating_uses_live_payload(client, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service

    monkeypatch.setenv("AHREFS_API_KEY", "test-token")

    async def fake_get(url, params):
        assert "public/domain-rating-free" in url
        assert params["target"] == "hp.com"
        return {
            "domain_rating": {
                "domain_rating": 91.0,
                "license": "http://ahrefs.com/legal/domain-rating-license",
            }
        }

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    payload = client.get("/api/module-02/ahrefs/domain-rating", params={"target": "hp.com"}).json()
    assert payload["status"] == "available"
    assert payload["provider"] == "ahrefs"
    assert payload["source"] == "ahrefs_public"
    assert payload["domain_rating"] == 91.0
    assert payload["attribution"] == "Domain Rating by Ahrefs"


def test_ahrefs_url_rating_and_backlinks(client, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service

    monkeypatch.setenv("AHREFS_API_KEY", "test-token")

    async def fake_get(url, params):
        if "url-rating" in url:
            return {"url_rating": {"url_rating": 42.5, "ahrefs_rank": 80}}
        if "backlinks-stats" in url:
            return {"metrics": {"live": 10, "live_refdomains": 4, "all_time": 20, "all_time_refdomains": 7}}
        if "all-backlinks" in url:
            return {
                "backlinks": [
                    {
                        "url_from": "https://news.example/hp",
                        "url_to": "https://hp.com/",
                        "anchor": "HP",
                        "nofollow": False,
                    }
                ]
            }
        if "refdomains" in url:
            return {"refdomains": [{"domain": "news.example", "domain_rating": 70, "backlinks": 3}]}
        raise AssertionError(url)

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    url_rating = client.get(
        "/api/module-02/ahrefs/url-rating",
        params={"target": "https://hp.com/laptops"},
    ).json()
    assert url_rating["url_rating"] == 42.5
    stats = client.get("/api/module-02/ahrefs/backlinks-stats", params={"target": "hp.com"}).json()
    assert stats["metrics"]["live_refdomains"] == 4
    backlinks = client.get("/api/module-02/ahrefs/backlinks", params={"target": "hp.com", "limit": 10}).json()
    assert backlinks["count"] == 1
    assert backlinks["items"][0]["source_url"] == "https://news.example/hp"
    refs = client.get("/api/module-02/ahrefs/referring-domains", params={"target": "hp.com"}).json()
    assert refs["items"][0]["referring_domain"] == "news.example"


def test_ahrefs_refresh_stores_licensed_dr(client, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service

    monkeypatch.setenv("AHREFS_API_KEY", "test-token")

    async def fake_get(url, params):
        if "domain-rating" in url:
            return {"domain_rating": {"domain_rating": 64, "ahrefs_rank": 100}}
        if "url-rating" in url:
            return {"url_rating": {"url_rating": 22, "ahrefs_rank": 200}}
        return {}

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    refreshed = client.post(
        "/api/module-02/ahrefs/refresh",
        params={"target": "hp.com", "url": "https://hp.com/laptops"},
    ).json()
    assert refreshed["status"] == "ok"
    assert refreshed["stored"]["domain_rating"]["score"] == 64
    assert refreshed["stored"]["domain_rating"]["licensed"] is True
    assert refreshed["stored"]["url_rating"]["score"] == 22
    lookup = client.get("/api/module-02/dr-ur", params={"domain": "hp.com", "url": "https://hp.com/laptops"}).json()
    assert lookup["domain_rating"]["score"] == 64
    assert lookup["domain_rating"]["provider"] == "ahrefs"
    assert lookup["url_rating"]["score"] == 22


def test_crawl_stores_ahrefs_backlinks_in_inbound_index(client, mapping_fetcher, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service

    monkeypatch.setenv("AHREFS_API_KEY", "paid-token")

    async def fake_get(url, params):
        del params
        if "public/domain-rating-free" in url:
            return {"domain_rating": {"domain_rating": 45.0}}
        if "all-backlinks" in url:
            return {
                "backlinks": [
                    {
                        "url_from": "https://news.example/review",
                        "url_to": "https://example.com/",
                        "anchor": "Example",
                        "nofollow": False,
                    }
                ]
            }
        if "refdomains" in url:
            return {"refdomains": [{"domain": "news.example", "domain_rating": 50, "backlinks": 1}]}
        if "url-rating" in url:
            return {"url_rating": {"url_rating": 12}}
        raise AssertionError(url)

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    body = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"}).json()
    assert body["domain_rating"]["score"] == 45
    assert body["ahrefs"]["stored_links"] == 1
    inbound = body["crawler_profile"]["inbound_links"]
    assert any(
        row["source_url"] == "https://news.example/review" and row.get("discovery_source") == "ahrefs_api"
        for row in inbound
    )


def test_crawl_401_does_not_invent_ahrefs_backlinks(client, mapping_fetcher, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service
    from modules.module_02_backlinks.ahrefs.client import AhrefsApiError

    monkeypatch.setenv("AHREFS_API_KEY", "public-only-token")

    async def fake_get(url, params):
        del params
        if "public/domain-rating-free" in url:
            return {"domain_rating": {"domain_rating": 41.0}}
        raise AhrefsApiError(
            "Ahrefs rejected this key for Site Explorer (401 Unauthorized).",
            status_code=401,
        )

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    body = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"}).json()
    assert body["domain_rating"]["score"] == 41
    assert (body["ahrefs"] or {}).get("stored_links", 0) == 0
    inbound = body["crawler_profile"]["inbound_links"]
    assert not any(row.get("discovery_source") == "ahrefs_api" for row in inbound)


def test_site_explorer_401_does_not_invent_backlinks(client, monkeypatch):
    from modules.module_02_backlinks.ahrefs import service as ahrefs_service
    from modules.module_02_backlinks.ahrefs.client import AhrefsApiError

    monkeypatch.setenv("AHREFS_API_KEY", "public-only-token")

    async def fake_get(url, params):
        del params
        if "public/domain-rating-free" in url:
            return {"domain_rating": {"domain_rating": 40.0}}
        raise AhrefsApiError(
            "Ahrefs rejected this key for Site Explorer (401 Unauthorized).",
            status_code=401,
        )

    monkeypatch.setattr(ahrefs_service, "ahrefs_get", fake_get)
    dr = client.get("/api/module-02/ahrefs/domain-rating", params={"target": "hp.com"}).json()
    assert dr["domain_rating"] == 40.0
    backlinks = client.get("/api/module-02/ahrefs/backlinks", params={"target": "hp.com"}).json()
    assert backlinks["status"] == "unavailable"
    assert backlinks["items"] == []
    assert "401" in backlinks["message"]
