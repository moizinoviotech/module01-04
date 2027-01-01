"""Module 02 AH-M01 Domain Rating and URL Rating."""
from __future__ import annotations

from shared.crawler.store import get_store, reset_store


def reset_module_02() -> None:
    from modules.module_02_backlinks.dr_ur.repository import reset_rating_repository
    from modules.module_02_backlinks.dr_ur.service import reset_domain_url_rating_service
    from modules.module_02_backlinks.shared.discover_backlinks import reset_backlink_discovery_cache

    reset_store()
    reset_rating_repository()
    reset_domain_url_rating_service()
    reset_backlink_discovery_cache()


def test_health_and_missing_target(client):
    reset_module_02()
    health = client.get("/api/module-02/health")
    assert health.status_code == 200
    assert health.json()["feature"] == "module-02-backlinks"
    legacy = client.get("/api/v1/backlinks/health")
    assert legacy.status_code == 200
    missing = client.get("/api/module-02/dr-ur")
    assert missing.status_code == 400


def test_unlicensed_scores_are_withheld(client):
    reset_module_02()
    payload = client.get("/api/module-02/dr-ur", params={"domain": "coffee.example"}).json()
    assert payload["domain"] == "coffee.example"
    assert payload["domain_rating"]["score"] is None
    assert payload["domain_rating"]["licensed"] is False
    assert payload["domain_rating"]["status"] == "unlicensed"
    assert payload["domain_rating"]["scale"] == "0-100"
    assert payload["url_rating"]["score"] is None
    assert payload["internal_domain_strength"]["provider"] == "internal_crawler"
    assert payload["internal_domain_strength"]["score"] is None
    assert "not Google" in payload["disclaimer"]

    rejected = client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "coffee.example",
            "score": 72,
            "provider": "ahrefs",
            "licensed": False,
            "source": "authorized_import",
        },
    )
    assert rejected.status_code == 400
    still = client.get("/api/module-02/dr-ur", params={"domain": "coffee.example"}).json()
    assert still["domain_rating"]["score"] is None


def test_licensed_scores_include_provider_scale_and_date(client):
    reset_module_02()
    created = client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "https://www.coffee.example",
            "score": 64,
            "provider": "licensed_provider",
            "scale": "0-100",
            "licensed": True,
            "source": "authorized_import",
            "observed_at": "2026-12-31T18:00:00+00:00",
        },
    )
    assert created.status_code == 200
    body = created.json()
    assert body["score"] == 64
    assert body["provider"] == "licensed_provider"
    assert body["scale"] == "0-100"
    assert body["observed_at"]
    assert body["licensed"] is True

    page = client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "ur",
            "url": "https://coffee.example/beans",
            "score": 41.5,
            "provider": "licensed_provider",
            "licensed": True,
            "source": "authorized_import",
        },
    )
    assert page.status_code == 200

    lookup = client.get(
        "/api/module-02/dr-ur",
        params={"domain": "coffee.example", "url": "https://coffee.example/beans"},
    )
    assert lookup.status_code == 200
    data = lookup.json()
    assert data["domain_rating"]["score"] == 64
    assert data["domain_rating"]["provider"] == "licensed_provider"
    assert data["domain_rating"]["scale"] == "0-100"
    assert data["domain_rating"]["observed_at"]
    assert data["url_rating"]["score"] == 41.5
    assert data["url_rating"]["licensed"] is True


def _seed_memory_link(source_url: str, target_url: str) -> None:
    store = get_store()
    links = getattr(store, "links", None)
    assert isinstance(links, dict)
    links[(source_url, target_url)] = {
        "id": f"{source_url}->{target_url}",
        "source_url": source_url,
        "target_url": target_url,
        "nofollow": False,
        "first_seen_at": "2026-12-31T00:00:00+00:00",
        "last_seen_at": "2026-12-31T00:00:00+00:00",
    }


def test_internal_crawler_strength_is_labeled_separately(client):
    reset_module_02()
    _seed_memory_link("https://news.example/post", "https://coffee.example/")
    _seed_memory_link("https://blog.example/review", "https://coffee.example/beans")
    payload = client.get(
        "/api/module-02/dr-ur",
        params={"domain": "coffee.example", "url": "https://coffee.example/beans"},
    ).json()
    domain_strength = payload["internal_domain_strength"]
    page_strength = payload["internal_page_strength"]
    assert domain_strength["score"] is not None
    assert domain_strength["licensed"] is False
    assert domain_strength["provider"] == "internal_crawler"
    assert "not Ahrefs" in domain_strength["disclaimer"]
    assert page_strength["score"] is not None
    assert payload["domain_rating"]["score"] is None


def test_compare_keeps_unlicensed_empty(client):
    reset_module_02()
    client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "left.example",
            "score": 80,
            "provider": "moz_api",
            "licensed": True,
            "source": "moz_api",
        },
    )
    compared = client.get(
        "/api/module-02/dr-ur/compare",
        params={"left": "left.example", "right": "right.example"},
    )
    assert compared.status_code == 200
    body = compared.json()
    assert body["left"]["domain_rating"]["score"] == 80
    assert body["right"]["domain_rating"]["score"] is None
    assert body["right"]["domain_rating"]["licensed"] is False
    assert body["winner"] is None
    assert body["delta"]["licensed_dr"] is None


def test_crawler_profile_lists_referring_domains_and_strong_pages(client):
    reset_module_02()
    _seed_memory_link("https://news.example/post", "https://coffee.example/")
    _seed_memory_link("https://blog.example/review", "https://coffee.example/beans")
    _seed_memory_link("https://review.example/taste", "https://coffee.example/beans")
    _seed_memory_link("https://coffee.example/about", "https://coffee.example/beans")
    payload = client.get(
        "/api/module-02/dr-ur",
        params={"domain": "coffee.example", "url": "https://coffee.example/beans"},
    ).json()
    profile = payload["crawler_profile"]
    referring = {row["referring_domain"] for row in profile["referring_domains"]}
    assert referring == {"news.example", "blog.example", "review.example"}
    assert "coffee.example" not in referring
    assert profile["empty_reason"] is None
    strong = [row["url"] for row in profile["strong_pages"]]
    assert strong[0].endswith("/beans")
    assert profile["strong_pages"][0]["referring_domains"] == 2
    inbound_sources = {row["source_domain"] for row in profile["inbound_links"]}
    assert inbound_sources == {"blog.example", "review.example"}
    assert payload["internal_page_strength"]["signals"]["internal_inbound_links"] == 1
    assert any(row["source_url"].endswith("/about") for row in profile["internal_links"])
    assert payload["internal_graph_strength"]["score"] is not None
    assert payload["domain_rating"]["score"] is None


def test_observation_history_and_compare_winner(client):
    reset_module_02()
    client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "left.example",
            "score": 40,
            "provider": "licensed_provider",
            "licensed": True,
            "source": "authorized_import",
            "observed_at": "2026-12-01T00:00:00+00:00",
        },
    )
    client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "left.example",
            "score": 70,
            "provider": "licensed_provider",
            "licensed": True,
            "source": "authorized_import",
            "observed_at": "2026-12-31T00:00:00+00:00",
        },
    )
    client.post(
        "/api/module-02/dr-ur/observations",
        json={
            "metric": "dr",
            "target": "right.example",
            "score": 55,
            "provider": "moz_api",
            "licensed": True,
            "source": "moz_api",
        },
    )
    history = client.get("/api/module-02/dr-ur/history", params={"domain": "left.example"}).json()
    scores = [row["score"] for row in history["observation_history"]["dr"]]
    assert scores == [70, 40]
    compared = client.get(
        "/api/module-02/dr-ur/compare",
        params={"left": "left.example", "right": "right.example"},
    ).json()
    assert compared["delta"]["licensed_dr"]["delta"] == 15
    assert compared["winner"]["side"] == "left"
    assert compared["winner"]["domain"] == "left.example"
    lookup = client.get("/api/module-02/dr-ur", params={"domain": "left.example"}).json()
    assert lookup["domain_rating"]["score"] == 70


def test_crawl_tracking_url_keeps_domain_backlinks_and_homepage_metrics(client, mapping_fetcher, monkeypatch):
    reset_module_02()

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "serpapi",
            "query": q,
            "organic_results": [
                {"url": "https://example.com/", "position": 4, "title": "Example"},
            ],
            "search_information": {"total_results": 1},
        }

    async def fake_index(domain):
        del domain
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.live_google_organic",
        fake_organic,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.fetch_dataforseo_backlinks",
        fake_index,
    )
    _seed_memory_link("https://news.example/review", "https://example.com/")
    body = client.post(
        "/api/module-02/dr-ur/crawl",
        json={"domain": "https://example.com/?srsltid=tracking-token"},
    ).json()
    assert body["url"] == "https://example.com/"
    inbound = body["crawler_profile"]["inbound_links"]
    assert any(row["source_url"] == "https://news.example/review" for row in inbound)
    assert body["internal_page_strength"] is not None
    assert body["url_rating"]["score"] is None
    assert "paid Site Explorer" in (body["url_rating"].get("message") or "")
    assert body["serp_url_presence"]["score"] == 4


def test_crawl_accepts_pasted_page_url(client, mapping_fetcher):
    reset_module_02()
    crawled = client.post(
        "/api/module-02/dr-ur/crawl",
        json={"domain": "https://example.com/", "url": "https://example.com/about"},
    )
    assert crawled.status_code == 200
    body = crawled.json()
    assert body["crawl"]["start_url"].rstrip("/").endswith("about") or body["crawl"]["pages_indexed"] >= 1
    assert body["crawler_profile"]["indexed_pages"] or body["crawl"]["pages_indexed"] >= 1


def test_crawl_builds_internal_outbound_and_strong_pages(client, mapping_fetcher):
    reset_module_02()
    crawled = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"})
    assert crawled.status_code == 200
    body = crawled.json()
    assert body["crawl"]["pages_indexed"] >= 1
    assert body["crawl"]["stored_links"] >= 1
    profile = body["crawler_profile"]
    assert profile["indexed_pages"]
    assert profile["internal_links"] or profile["outbound_links"]
    assert body["internal_graph_strength"]["score"] is not None or profile["outbound_links"]
    assert body["domain_rating"]["score"] is None
    about = next((row for row in profile["strong_pages"] if str(row["url"]).rstrip("/").endswith("/about")), None)
    if about:
        assert about["internal_inbound_links"] >= 1
    outbound_hosts = {row["target_domain"] for row in profile["outbound_links"]}
    assert "other.test" in outbound_hosts or profile["outbound_domains"]


def test_crawl_stores_live_verified_serp_backlink(client, mapping_fetcher, monkeypatch):
    reset_module_02()
    mapping_fetcher.pages["https://other.test/review"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": """
        <html>
          <head><title>Review</title></head>
          <body>
            <a href="https://example.com/">Visit Example</a>
          </body>
        </html>
        """,
    }

    async def fake_organic(q, **kwargs):
        assert "example.com" in q
        return {
            "status": "available",
            "provider": "serpapi",
            "query": q,
            "organic_results": [{"url": "https://other.test/review", "title": "Review"}],
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0, "message": "skipped"}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.live_google_organic",
        fake_organic,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"}).json()
    discovery = body["backlink_discovery"]
    assert discovery["verified_links"] >= 1
    inbound = {row["source_url"] for row in body["crawler_profile"]["inbound_links"]}
    assert any("other.test/review" in url for url in inbound)
    referring = {row["referring_domain"] for row in body["crawler_profile"]["referring_domains"]}
    assert "other.test" in referring
    assert body["internal_domain_strength"]["score"] is not None
    assert body["domain_rating"]["score"] is None
    presence = body["serp_domain_presence"]
    assert presence["provider"] == "serpapi"
    assert presence["licensed"] is False
    assert presence["score"] is not None
    assert "not Ahrefs Domain Rating" in presence["disclaimer"]


def test_serp_url_position_is_not_ahrefs_ur(client, mapping_fetcher, monkeypatch):
    reset_module_02()

    async def fake_organic(q, **kwargs):
        if "example.com/about" in str(q):
            return {
                "status": "available",
                "provider": "serpapi",
                "query": q,
                "organic_results": [
                    {"url": "https://example.com/about", "position": 3, "title": "About"},
                ],
                "search_information": {"total_results": 1},
            }
        return {
            "status": "available",
            "provider": "serpapi",
            "query": q,
            "organic_results": [],
            "search_information": {"total_results": 0},
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.live_google_organic",
        fake_organic,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post(
        "/api/module-02/dr-ur/crawl",
        json={"domain": "example.com", "url": "https://example.com/about"},
    ).json()
    presence = body["serp_url_presence"]
    assert presence["score"] == 3
    assert presence["scale"] == "SERP position"
    assert presence["licensed"] is False
    assert "not Ahrefs URL Rating" in presence["disclaimer"]
    assert body["url_rating"]["score"] is None


def test_mention_without_href_is_not_a_backlink(client, mapping_fetcher, monkeypatch):
    reset_module_02()
    mapping_fetcher.pages["https://other.test/mention"] = {
        "status_code": 200,
        "content_type": "text/html; charset=utf-8",
        "content": "<html><body><p>Read more at example.com today</p></body></html>",
    }

    async def fake_organic(q, **kwargs):
        return {
            "status": "available",
            "provider": "serpapi",
            "organic_results": [{"url": "https://other.test/mention", "title": "Mention"}],
        }

    async def fake_index(domain):
        return {"status": "skipped", "items": [], "stored_links": 0}

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.live_google_organic",
        fake_organic,
    )
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.fetch_dataforseo_backlinks",
        fake_index,
    )
    body = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"}).json()
    assert body["backlink_discovery"]["verified_links"] == 0
    assert body["backlink_discovery"]["mention_only"] >= 1
    inbound = {row["source_url"] for row in body["crawler_profile"]["inbound_links"]}
    assert not any("other.test/mention" in url for url in inbound)
    assert body["domain_rating"]["score"] is None


def test_dataforseo_index_backlinks_are_stored(client, mapping_fetcher, monkeypatch):
    reset_module_02()

    async def fake_organic(q, **kwargs):
        return {"status": "unavailable", "provider": "none", "organic_results": []}

    async def fake_post(url, body, *, retries=0):
        assert "backlinks/backlinks/live" in url
        return {
            "status_code": 20000,
            "tasks": [
                {
                    "status_code": 20000,
                    "result": [
                        {
                            "items": [
                                {
                                    "url_from": "https://news.test/post",
                                    "url_to": "https://example.com/",
                                    "anchor": "Example",
                                    "dofollow": True,
                                }
                            ]
                        }
                    ],
                }
            ],
        }

    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks.live_google_organic",
        fake_organic,
    )
    monkeypatch.setenv("DATAFORSEO_LOGIN", "login")
    monkeypatch.setenv("DATAFORSEO_PASSWORD", "password")
    monkeypatch.delenv("DATAFORSEO_SKIP_BACKLINKS", raising=False)
    monkeypatch.setattr(
        "modules.module_02_backlinks.shared.discover_backlinks._post_dataforseo",
        fake_post,
    )
    body = client.post("/api/module-02/dr-ur/crawl", json={"domain": "example.com"}).json()
    referring = {row["referring_domain"] for row in body["crawler_profile"]["referring_domains"]}
    assert "news.test" in referring
    inbound = body["crawler_profile"]["inbound_links"]
    assert any(row["source_url"].endswith("/post") and row["anchor_text"] == "Example" for row in inbound)
    assert body["backlink_discovery"]["index"]["stored_links"] >= 1
    assert body["domain_rating"]["score"] is None
