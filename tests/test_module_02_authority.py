"""Tests for Module 02 crawler authority and network graph."""
from __future__ import annotations

from modules.module_02_backlinks.authority.analysis import (
    REFERRING_IPS,
    build_network,
    crawler_authority,
)
from modules.module_02_backlinks.authority.service import reset_authority_service
from modules.module_02_backlinks.dr_ur.repository import reset_rating_repository
from modules.module_02_backlinks.dr_ur.service import reset_domain_url_rating_service
from modules.module_02_backlinks.shared.discover_backlinks import reset_backlink_discovery_cache
from shared.crawler.store import get_store, reset_store


def reset_module_02_authority() -> None:
    reset_store()
    reset_rating_repository()
    reset_domain_url_rating_service()
    reset_authority_service()
    reset_backlink_discovery_cache()


def _seed_memory_link(source_url: str, target_url: str, *, nofollow: bool = False) -> None:
    store = get_store()
    links = getattr(store, "links", None)
    assert isinstance(links, dict)
    links[(source_url, target_url)] = {
        "id": f"{source_url}->{target_url}",
        "source_url": source_url,
        "target_url": target_url,
        "nofollow": nofollow,
        "first_seen_at": "2026-12-31T00:00:00+00:00",
        "last_seen_at": "2026-12-31T00:00:00+00:00",
    }


LINKS = [
    {
        "source_url": "https://news.example/story",
        "target_url": "https://coffee.example/",
        "nofollow": False,
    },
    {
        "source_url": "https://coffee.example/",
        "target_url": "https://tea.example/",
        "nofollow": False,
    },
    {
        "source_url": "https://coffee.example/",
        "target_url": "https://coffee.example/beans",
        "nofollow": False,
    },
]


def test_build_network_from_indexed_links():
    network = build_network("coffee.example", LINKS)
    kinds = {node["id"]: node["kind"] for node in network["nodes"]}
    assert kinds["coffee.example"] == "tracked"
    assert kinds["news.example"] == "referring"
    assert kinds["tea.example"] == "outbound"
    assert any(node["kind"] == "page" for node in network["nodes"])
    edge_kinds = {(edge["from"], edge["to"], edge["kind"]) for edge in network["edges"]}
    assert ("news.example", "coffee.example", "inbound") in edge_kinds
    assert ("coffee.example", "tea.example", "outbound") in edge_kinds
    for node in network["nodes"]:
        assert "x" in node and "y" in node


def test_crawler_authority_is_not_ahrefs():
    empty = crawler_authority([], domain="coffee.example")
    assert empty["score"] is None
    assert empty["licensed"] is False
    assert "Ahrefs Authority Score" in empty["disclaimer"]

    scored = crawler_authority(LINKS, domain="coffee.example")
    assert scored["score"] is not None
    assert scored["status"] == "estimated"
    assert scored["provider"] == "internal_crawler"
    assert scored["licensed"] is False
    assert REFERRING_IPS["count"] is None
    assert REFERRING_IPS["items"] == []


def test_authority_api_uses_store_and_withholds_ahrefs(client):
    reset_module_02_authority()
    missing = client.get("/api/module-02/authority")
    assert missing.status_code == 400

    empty = client.get("/api/module-02/authority", params={"domain": "coffee.example"}).json()
    assert empty["crawler_authority"]["score"] is None
    assert empty["ahrefs_authority_score"]["score"] is None
    assert empty["referring_ips"]["count"] is None

    _seed_memory_link("https://news.example/story", "https://coffee.example/")
    _seed_memory_link("https://coffee.example/", "https://tea.example/")
    _seed_memory_link("https://coffee.example/", "https://coffee.example/beans")
    payload = client.get("/api/module-02/authority", params={"domain": "coffee.example"}).json()
    assert payload["crawler_authority"]["score"] is not None
    assert payload["ahrefs_authority_score"]["score"] is None
    assert payload["ahrefs_authority_score"]["licensed"] is False
    assert payload["network"]["counts"]["referring_domains"] == 1
    assert payload["network"]["counts"]["outbound_domains"] == 1
    assert payload["profile"]["referring_domains"][0]["referring_domain"] == "news.example"
    assert payload["referring_ips"]["items"] == []
    assert "not invented" in (payload["referring_ips"]["message"] or "").lower() or "not shown" in (
        payload["referring_ips"]["message"] or ""
    ).lower()


def test_authority_crawl_indexed_fixture(client, mapping_fetcher):
    reset_module_02_authority()
    payload = client.post("/api/module-02/authority/crawl", json={"domain": "example.com"}).json()
    assert payload["domain"] == "example.com"
    assert payload["harvest"]["harvested"] is True
    assert payload["harvest"]["pages_indexed"] >= 1
    kinds = {node["kind"] for node in payload["network"]["nodes"]}
    assert "tracked" in kinds
    assert "outbound" in kinds or "page" in kinds
    assert payload["ahrefs_authority_score"]["score"] is None
    assert payload["referring_ips"]["count"] is None
