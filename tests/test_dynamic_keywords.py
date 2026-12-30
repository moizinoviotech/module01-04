"""Dynamic keyword processing tests for previously unseen Module 01 seeds."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.keywords_explorer.keyword_difficulty import calculate_difficulty
from modules.module_01_keyword_research.keywords_explorer.keyword_suggestions import generate_suggestions
from modules.module_01_keyword_research.keywords_explorer.repository import (
    get_keyword_repository,
    reset_keyword_repository,
)
from modules.module_01_keyword_research.keywords_explorer.search_intent import classify_intent
from modules.module_01_keyword_research.keywords_explorer.service import (
    get_keywords_explorer_service,
    reset_keywords_explorer_service,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import normalize_keyword, tokenize
from modules.module_01_keyword_research.shared_services.service import (
    get_keyword_research_service,
    reset_keyword_research_service,
)
from shared.crawler.store import get_store, reset_store

UNSEEN_SEEDS = [
    "quantum computing",
    "electric vehicles",
    "organic skincare",
    "cybersecurity",
    "coffee machines",
    "real estate investment",
    "cloud hosting",
    "solar panels",
    "running shoes",
    "artificial intelligence",
]


@pytest.fixture(autouse=True)
def isolated_dynamic_keywords():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_keyword_research_service()
    yield


async def seed_page(*, url: str, hostname: str, title: str, html: str, headings: dict | None = None) -> None:
    store = get_store()
    domain = await store.upsert_domain(hostname, url_count=1)
    url_row = await store.upsert_url(
        url,
        hostname=hostname,
        scheme="https",
        domain_id=domain["id"],
        crawl_status="fetched_successfully",
    )
    await store.upsert_page(
        url_row["id"],
        http_status=200,
        title=title,
        meta_description=title,
        final_url=url,
        html=html,
        headings=headings or {"h1": [title]},
    )


def test_normalize_keeps_unicode_numbers_and_phrases():
    assert normalize_keyword("  Quantum Computing! ") == "quantum computing"
    assert normalize_keyword("Café Espresso") == "café espresso"
    assert normalize_keyword("iPhone 15 Pro") == "iphone 15 pro"
    assert tokenize("量子计算") == ["量子计算"]
    assert normalize_keyword("量子计算") == "量子计算"
    assert normalize_keyword("???") == ""


def test_intent_classifies_unseen_phrases_without_topic_lists():
    assert classify_intent("quantum computing")["intent"] == "informational"
    assert classify_intent("buy running shoes")["intent"] == "transactional"
    assert classify_intent("best cloud hosting review")["intent"] == "commercial"
    assert classify_intent("solar panels login")["intent"] == "navigational"
    explained = classify_intent("organic skincare")
    assert explained["explanation"]
    assert explained["intent"] in {"informational", "commercial", "transactional", "navigational"}


def test_difficulty_is_unavailable_without_crawler_pages():
    result = calculate_difficulty("cybersecurity", [])
    assert result["difficulty"] is None
    assert result["difficulty_status"] == "unavailable"
    assert result["search_volume"] is None
    assert result["cpc"] is None
    unmatched = calculate_difficulty(
        "cybersecurity",
        [{"url": "https://python.example/", "title": "Python", "body_text": "python docs", "headings": {}}],
    )
    assert unmatched["difficulty"] is None
    assert unmatched["difficulty_status"] == "unavailable"


@pytest.mark.asyncio
async def test_unseen_seeds_are_accepted_persisted_and_deduplicated():
    service = get_keywords_explorer_service()
    first_ids = {}
    for seed in UNSEEN_SEEDS:
        discovered = await service.discover_seed(seed)
        assert discovered["status"] == "no_crawler_data"
        assert discovered["discovered_keywords"][0]["normalized_keyword"] == normalize_keyword(seed)
        assert discovered["related"] == []
        assert discovered["questions"] == []
        saved = discovered["seed_keyword"]
        assert saved["normalized_keyword"] == normalize_keyword(seed)
        assert saved["intent"] in {"informational", "commercial", "transactional", "navigational"}
        assert saved["search_volume"] is None
        assert saved["cpc"] is None
        assert saved["difficulty"] is None
        assert saved["difficulty_status"] == "unavailable"
        first_ids[seed] = saved["id"]
        again = await service.save_keyword(seed)
        assert again["id"] == saved["id"]
    listed = await service.list_keywords(limit=100, offset=0)
    assert listed["total"] == len(UNSEEN_SEEDS)
    repo = get_keyword_repository()
    assert len(repo.keywords) == len(UNSEEN_SEEDS)
    assert first_ids["quantum computing"]


@pytest.mark.asyncio
async def test_single_multi_long_tail_numeric_and_language_keywords():
    service = get_keywords_explorer_service()
    samples = [
        "cybersecurity",
        "cloud hosting",
        "best organic skincare for sensitive skin",
        "windows 11 cloud hosting",
        "Kaffeemaschinen",
        "véhicules électriques",
    ]
    for keyword in samples:
        saved = await service.save_keyword(keyword)
        assert saved["normalized_keyword"] == normalize_keyword(keyword)
        assert saved["id"]
        matching = await get_keyword_research_service().magic_tool(query=keyword, mode="matching")
        assert matching["seed"] == normalize_keyword(keyword)
        assert matching.get("seed_keyword", {}).get("id") == saved["id"]


@pytest.mark.asyncio
async def test_suggestions_come_only_from_matching_crawler_pages():
    await seed_page(
        url="https://quantum.example/",
        hostname="quantum.example",
        title="Quantum computing research",
        html="<html><body><h1>Quantum computing</h1><p>How to start quantum computing with qubits and algorithms.</p></body></html>",
        headings={"h1": ["Quantum computing"]},
    )
    await seed_page(
        url="https://unrelated.example/",
        hostname="unrelated.example",
        title="Garden watering tips",
        html="<html><body><h1>Garden watering</h1><p>Best hose for summer plants.</p></body></html>",
        headings={"h1": ["Garden watering"]},
    )
    pages = await get_keywords_explorer_service().adapter.pages_matching_seed("quantum computing")
    assert pages
    assert all("quantum" in (page.get("hostname") or "") for page in pages)
    suggestions = generate_suggestions("quantum computing", pages, limit=20)
    assert suggestions
    assert all("garden" not in item["normalized_keyword"] for item in suggestions)
    assert all(
        ("quantum" in item["normalized_keyword"] and "computing" in item["normalized_keyword"])
        or item["normalized_keyword"].startswith("how to")
        for item in suggestions
    )
    loose = generate_suggestions(
        "quantum computing",
        pages
        + [
            {
                "page_id": "p-unrelated",
                "title": "Cloud computing notes",
                "body_text": "cloud computing cloud computing",
                "headings": {"h1": ["Cloud computing"]},
            }
        ],
        limit=20,
    )
    assert all(item["normalized_keyword"] != "cloud computing" for item in loose)
    discovered = await get_keywords_explorer_service().discover_seed("quantum computing")
    assert discovered["status"] == "ok"
    assert discovered["seed_keyword"]["normalized_keyword"] == "quantum computing"
    assert discovered["suggestions"]
    missed = await get_keywords_explorer_service().discover_seed("running shoes")
    assert missed["status"] == "no_crawler_data"
    assert missed["seed_keyword"]["normalized_keyword"] == "running shoes"
    assert missed["discovered_keywords"][0]["normalized_keyword"] == "running shoes"
    assert missed["related"] == []


def test_api_accepts_unseen_keywords(client):
    for seed in UNSEEN_SEEDS:
        saved = client.post("/api/module-01/keywords", json={"keyword": seed})
        assert saved.status_code == 200, seed
        body = saved.json()
        assert body["normalized_keyword"] == normalize_keyword(seed)
        assert body["search_volume"] is None
        discovered = client.post("/api/module-01/keywords/discover/seed", json={"keyword": seed})
        assert discovered.status_code == 200, seed
        payload = discovered.json()
        assert payload["seed_keyword"]["id"] == body["id"]
        magic = client.get("/api/module-01/magic-tool", params={"q": seed, "mode": "matching"})
        assert magic.status_code == 200, seed
        pkd = client.post("/api/module-01/personal-kd", json={"domain": "example.com", "keyword": seed})
        assert pkd.status_code == 200, seed
    invalid = client.post("/api/module-01/keywords", json={"keyword": "???"})
    assert invalid.status_code == 400
    unicode_saved = client.post("/api/module-01/keywords", json={"keyword": "Café espresso"})
    assert unicode_saved.status_code == 200
    assert unicode_saved.json()["normalized_keyword"] == "café espresso"
    listed = client.get("/api/module-01/keywords", params={"limit": 50, "offset": 0})
    assert listed.status_code == 200
    assert listed.json()["total"] >= len(UNSEEN_SEEDS)
