"""Tests for Module 01 Keywords Explorer."""
from __future__ import annotations

import asyncio

import pytest

from modules.module_01_keyword_research.keywords_explorer.keyword_clustering import cluster_keywords
from modules.module_01_keyword_research.keywords_explorer.keyword_difficulty import calculate_difficulty
from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import (
    deduplicate_keywords,
    discover_keywords_from_pages,
    extract_from_page,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_suggestions import generate_suggestions
from modules.module_01_keyword_research.keywords_explorer.parent_topic import generate_parent_topic
from modules.module_01_keyword_research.keywords_explorer.related_keywords import find_related_keywords
from modules.module_01_keyword_research.keywords_explorer.repository import reset_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.search_intent import classify_intent
from modules.module_01_keyword_research.keywords_explorer.service import (
    KeywordsExplorerError,
    get_keywords_explorer_service,
    reset_keywords_explorer_service,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    expand_seed_tokens,
    normalize_domain,
    normalize_keyword,
    seed_tokens_match,
)
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_keywords_explorer():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    yield
    reset_keyword_repository()
    reset_keywords_explorer_service()


async def seed_page(
    *,
    url: str,
    hostname: str,
    title: str | None = None,
    meta_description: str | None = None,
    headings: dict | None = None,
    html: str | None = None,
    inlink_count: int | None = 3,
) -> dict:
    store = get_store()
    domain = await store.upsert_domain(hostname, url_count=2)
    url_fields = {
        "hostname": hostname,
        "scheme": "https",
        "domain_id": domain["id"],
        "crawl_status": "fetched_successfully",
    }
    if inlink_count is not None:
        url_fields["inlink_count"] = inlink_count
    url_row = await store.upsert_url(url, **url_fields)
    page_fields = {
        "http_status": 200,
        "title": title,
        "meta_description": meta_description,
        "final_url": url,
    }
    if headings is not None:
        page_fields["headings"] = headings
    if html is not None:
        page_fields["html"] = html
    page = await store.upsert_page(url_row["id"], **page_fields)
    return {"domain": domain, "url": url_row, "page": page}


async def seed_coffee_site() -> None:
    await seed_page(
        url="https://coffee.example/beans",
        hostname="coffee.example",
        title="Best Coffee Beans Guide",
        meta_description="Compare arabica coffee beans and brewing tips",
        headings={"h1": ["Arabica Coffee Beans"], "h2": ["How to brew coffee"]},
        html="""
        <html><body>
          <h1>Arabica Coffee Beans</h1>
          <p>Buy arabica coffee beans for espresso and pour over brewing.</p>
          <p>Best coffee beans for home espresso machines.</p>
        </body></html>
        """,
    )
    await seed_page(
        url="https://coffee.example/brew",
        hostname="coffee.example",
        title="How to Brew Coffee",
        meta_description="A beginner guide to brewing coffee at home",
        headings={"h1": ["How to brew coffee"], "h2": ["Coffee brewing tips"]},
        html="<html><body><p>Learn how to brew coffee with fresh coffee beans.</p></body></html>",
    )
    await seed_page(
        url="https://insurance.example/auto",
        hostname="insurance.example",
        title="Car Insurance Quotes",
        meta_description="Compare car insurance prices",
        headings={"h1": ["Car Insurance"]},
        html="<html><body><p>Buy cheap car insurance online today.</p></body></html>",
    )
    store = get_store()
    await store.upsert_link(
        "https://referrer.example/blog",
        "https://coffee.example/beans",
        anchor_text="coffee beans",
    )


def test_domain_normalization():
    assert normalize_domain("Coffee.Example") == "coffee.example"
    assert normalize_domain("https://www.coffee.example/beans") == "www.coffee.example"
    assert normalize_domain("http://coffee.example/path?utm_source=x") == "coffee.example"
    assert normalize_domain("") is None
    assert normalize_domain("not a domain") is None
    assert normalize_domain("localhost") is None


def test_keyword_normalization_and_extraction():
    page = {
        "page_id": "p1",
        "title": "Best Coffee Beans",
        "meta_description": "Guide to coffee beans",
        "headings": {"h1": ["Arabica Coffee Beans"], "h2": []},
        "body_text": "Buy arabica coffee beans today",
    }
    extracted = extract_from_page(page)
    normalized = {item["normalized_keyword"] for item in extracted}
    assert "coffee beans" in normalized
    assert "best coffee beans" in normalized
    assert "the" not in normalized
    assert "buy" not in normalized
    junk_page = {
        "page_id": "p2",
        "title": "Apple Store",
        "meta_description": "Buy now",
        "headings": {"h1": ["Apple Store"]},
        "body_text": "Buy store watch laptop learn laptop for every python org",
    }
    junk = {item["normalized_keyword"] for item in extract_from_page(junk_page)}
    assert "buy" not in junk
    assert "store" not in junk
    assert "watch" not in junk
    assert "laptop learn" not in junk
    assert "laptop for every" not in junk
    assert "python org" not in junk
    assert all(item["normalized_keyword"] == normalize_keyword(item["keyword"]) for item in extracted)


def test_keyword_deduplication():
    items = [
        {"keyword": "Coffee Beans", "normalized_keyword": "coffee beans", "weight": 4, "occurrence_count": 1, "page_id": "p1"},
        {"keyword": "coffee beans", "normalized_keyword": "coffee beans", "weight": 1, "occurrence_count": 2, "page_id": "p2"},
        {"keyword": "espresso", "normalized_keyword": "espresso", "weight": 2, "occurrence_count": 1, "page_id": "p1"},
    ]
    deduped = deduplicate_keywords(items)
    beans = next(item for item in deduped if item["normalized_keyword"] == "coffee beans")
    assert beans["occurrence_count"] == 3
    assert set(beans["page_ids"]) == {"p1", "p2"}
    assert len(deduped) == 2


def test_related_keyword_generation():
    target = {
        "id": "1",
        "keyword": "coffee beans",
        "normalized_keyword": "coffee beans",
        "page_ids": ["p1", "p2"],
    }
    candidates = [
        target,
        {
            "id": "2",
            "keyword": "arabica coffee beans",
            "normalized_keyword": "arabica coffee beans",
            "page_ids": ["p1"],
        },
        {
            "id": "3",
            "keyword": "car insurance",
            "normalized_keyword": "car insurance",
            "page_ids": ["p9"],
        },
    ]
    related = find_related_keywords(target, candidates, min_score=10)
    names = [item["normalized_keyword"] for item in related]
    assert "arabica coffee beans" in names
    assert "car insurance" not in names
    assert related[0]["score_method"] == "internal_token_cooccurrence_v1"


def test_keyword_clustering_separates_unrelated_terms():
    keywords = [
        {"id": "1", "keyword": "coffee beans", "normalized_keyword": "coffee beans", "page_ids": ["p1"]},
        {"id": "2", "keyword": "arabica coffee beans", "normalized_keyword": "arabica coffee beans", "page_ids": ["p1"]},
        {"id": "3", "keyword": "car insurance", "normalized_keyword": "car insurance", "page_ids": ["p9"]},
    ]
    clusters = cluster_keywords(keywords, threshold=0.35)
    membership = {
        member["id"]: cluster["cluster_key"]
        for cluster in clusters
        for member in cluster["keywords"]
    }
    assert membership["1"] == membership["2"]
    assert membership["1"] != membership["3"]
    rerun = cluster_keywords(keywords, threshold=0.35)
    assert {cluster["cluster_key"] for cluster in clusters} == {cluster["cluster_key"] for cluster in rerun}


def test_search_intent_classification():
    assert classify_intent("buy coffee beans")["intent"] == "transactional"
    assert classify_intent("best coffee beans review")["intent"] == "commercial"
    assert classify_intent("coffee shop login")["intent"] == "navigational"
    informational = classify_intent("how to brew coffee")
    assert informational["intent"] == "informational"
    assert informational["method"] == "rule_based_v1"
    assert 0 < informational["confidence"] <= 0.95


def test_parent_topic_generation():
    cluster = {
        "cluster_key": "cluster_demo",
        "label": "coffee beans",
        "keywords": [
            {"keyword": "coffee beans", "normalized_keyword": "coffee beans", "similarity_score": 100},
            {"keyword": "arabica coffee beans", "normalized_keyword": "arabica coffee beans", "similarity_score": 80},
            {"keyword": "best coffee beans", "normalized_keyword": "best coffee beans", "similarity_score": 70},
        ],
    }
    topic = generate_parent_topic(cluster)
    assert "coffee" in topic["topic"]
    assert "beans" in topic["topic"]
    assert topic["method"] == "cluster_frequency_v1"


def test_difficulty_calculation_handles_missing_signals():
    pages = [
        {
            "url": "https://coffee.example/beans",
            "title": "Coffee Beans",
            "meta_description": "arabica coffee beans",
            "headings": {"h1": ["Coffee Beans"]},
            "body_text": "fresh coffee beans",
            "inlink_count": None,
        }
    ]
    result = calculate_difficulty("coffee beans", pages, links=None)
    assert 0 <= result["difficulty"] <= 100
    assert result["search_volume"] is None
    assert result["cpc"] is None
    assert "referring_domains" in result["missing_signals"]
    assert "inlinks" in result["missing_signals"]
    assert result["difficulty_method"] == "internal_kd_v1"

    with_links = calculate_difficulty(
        "coffee beans",
        [{**pages[0], "inlink_count": 4}],
        links=[{"source_url": "https://a.example/x", "target_url": "https://coffee.example/beans"}],
    )
    assert with_links["signals"]["referring_domains"]["status"] == "measured"
    assert with_links["signals"]["inlinks"]["status"] == "measured"


@pytest.mark.asyncio
async def test_seed_keyword_discovery_and_suggestions():
    await seed_coffee_site()
    pages = [
        page
        for page in await get_keywords_explorer_service().adapter.pages_matching_seed("coffee beans")
    ]
    suggestions = generate_suggestions("coffee beans", pages, limit=20)
    assert suggestions
    assert all(item["normalized_keyword"] != "coffee beans" for item in suggestions)
    assert all("relevance_score" in item for item in suggestions)
    result = await get_keywords_explorer_service().discover_seed("coffee beans")
    assert result["status"] == "ok"
    assert result["suggestions"]
    assert "Google" in result["disclaimer"]


@pytest.mark.asyncio
async def test_seed_matching_uses_whole_tokens_not_substrings():
    await seed_page(
        url="https://python.example/",
        hostname="python.example",
        title="Python interpretation guide",
        html="<html><body><h1>Interpretation</h1><p>Simple interpretation calculations.</p></body></html>",
        headings={"h1": ["Interpretation"]},
    )
    adapter = get_keywords_explorer_service().adapter
    assert await adapter.pages_matching_seed("python")
    assert await adapter.pages_matching_seed("erp") == []
    await seed_page(
        url="https://python.example/docs",
        hostname="python.example",
        title="Interpretation guide",
        html="<html><body><h1>Interpretation</h1><p>Simple interpretation calculations.</p></body></html>",
        headings={"h1": ["Interpretation"]},
    )
    url_only = [
        page
        for page in await adapter.pages_matching_seed("python")
        if page.get("url") == "https://python.example/docs"
    ]
    assert url_only == []
    assert seed_tokens_match("erp", "cloud erp")
    assert not seed_tokens_match("erp", "intuitive interpretation")
    missed = await get_keywords_explorer_service().discover_seed("erp server")
    assert missed["status"] == "no_crawler_data"
    assert missed["pages_indexed"] == 2
    assert missed["discovered_keywords"][0]["normalized_keyword"] == "erp server"
    assert missed["related"] == []
    assert missed["seed_keyword"]["normalized_keyword"] == "erp server"
    assert missed["seed_keyword"]["search_volume"] is None


@pytest.mark.asyncio
async def test_seed_matching_splits_compounds_and_plurals():
    await seed_page(
        url="https://phones.example/",
        hostname="phones.example",
        title="Mobile phones guide",
        html="<html><body><h1>Mobile phones</h1><p>SQLite is built into all mobile phones.</p></body></html>",
        headings={"h1": ["Mobile phones"]},
    )
    vocab = {"mobile", "phones", "guide", "best"}
    assert expand_seed_tokens("best mobilephone", vocab) == ["best", "mobile", "phone"]
    assert expand_seed_tokens("bestmobilephone", vocab) == ["best", "mobile", "phone"]
    adapter = get_keywords_explorer_service().adapter
    matched = await adapter.pages_matching_seed("best mobilephone")
    assert matched
    result = await get_keywords_explorer_service().discover_seed("best mobilephone")
    assert result["status"] == "ok"
    assert result["suggestions"]
    assert result["pages_matched"] >= 1


@pytest.mark.asyncio
async def test_magic_tool_reads_crawler_pages_for_seed():
    from modules.module_01_keyword_research.shared_services.service import (
        get_keyword_research_service,
        reset_keyword_research_service,
    )

    reset_keyword_research_service()
    await seed_coffee_site()
    matching = await get_keyword_research_service().magic_tool(query="coffee beans", mode="matching")
    assert matching["crawler_data_available"] is True
    assert matching["items"]
    assert any("coffee" in (item.get("normalized_keyword") or "") for item in matching["items"])
    questions = await get_keyword_research_service().magic_tool(query="coffee", mode="questions")
    assert questions["items"]
    assert all(
        (item.get("normalized_keyword") or "").split(" ")[0] in {"how", "what", "why", "when", "where", "who"}
        for item in questions["items"]
    )
    missed = await get_keyword_research_service().magic_tool(query="erp server", mode="matching")
    assert [item["normalized_keyword"] for item in missed["items"]] == ["erp server"]
    assert missed["seed_keyword"]["normalized_keyword"] == "erp server"
    assert missed["pages_indexed"] == 3
    assert missed["pages_matched"] == 0
    store = get_store()
    assert await store.list_queue("global") == []


@pytest.mark.asyncio
async def test_magic_tool_also_rank_and_people_also_talk():
    from modules.module_01_keyword_research.shared_services.service import (
        get_keyword_research_service,
        reset_keyword_research_service,
    )

    reset_keyword_research_service()
    await seed_coffee_site()
    also_rank = await get_keyword_research_service().magic_tool(query="coffee beans", mode="also_rank")
    assert also_rank["crawler_data_available"] is True
    assert also_rank["items"]
    assert all(item.get("normalized_keyword") != "coffee beans" for item in also_rank["items"])
    assert all(item.get("search_volume") is None and item.get("cpc") is None for item in also_rank["items"])
    paa = await get_keyword_research_service().magic_tool(query="coffee beans", mode="people_also_talk")
    assert paa["items"] == []
    assert "People also talk about" in (paa.get("message") or "")
    assert all(item.get("search_volume") is None for item in paa["items"])


@pytest.mark.asyncio
async def test_domain_discovery_uses_existing_crawler_data():
    await seed_coffee_site()
    result = await get_keywords_explorer_service().discover_domain("coffee.example")
    assert result["status"] == "ok"
    assert result["pages_examined"] == 2
    assert result["keywords"]
    assert result["search_volume"] is None
    assert result["cpc"] is None
    keywords = {item["normalized_keyword"] for item in result["keywords"]}
    assert any("coffee" in keyword for keyword in keywords)


@pytest.mark.asyncio
async def test_empty_crawler_results_do_not_start_a_crawl():
    result = await get_keywords_explorer_service().discover_domain("missing.example")
    assert result["status"] == "no_crawler_data"
    assert result["keywords"] == []
    seed = await get_keywords_explorer_service().discover_seed("unknown phrase")
    assert seed["status"] == "no_crawler_data"
    store = get_store()
    assert await store.list_pages() == []
    assert await store.list_queue("global") == []


@pytest.mark.asyncio
async def test_missing_optional_crawler_fields():
    await seed_page(
        url="https://sparse.example/",
        hostname="sparse.example",
        title="Sparse Coffee Page",
        meta_description=None,
        headings=None,
        html=None,
        inlink_count=None,
    )
    pages = await get_keywords_explorer_service().adapter.pages_for_domain("sparse.example")
    assert len(pages) == 1
    assert pages[0]["meta_description"] == ""
    assert pages[0]["html"] == ""
    extracted = discover_keywords_from_pages(pages)
    assert any(item["normalized_keyword"] == "sparse coffee page" or "coffee" in item["normalized_keyword"] for item in extracted)
    result = await get_keywords_explorer_service().discover_domain("sparse.example")
    assert result["status"] == "ok"
    difficulty = calculate_difficulty("sparse coffee page", pages, links=[])
    assert difficulty["signals"]["referring_domains"]["status"] == "unavailable"


@pytest.mark.asyncio
async def test_database_persistence_search_and_safe_delete():
    await seed_coffee_site()
    service = get_keywords_explorer_service()
    discovered = await service.discover_domain("coffee.example", limit=20)
    saved = discovered["keywords"][0]
    listed = await service.list_keywords(q="coffee", limit=50, offset=0)
    assert listed["total"] >= 1
    detail = await service.get_keyword(saved["id"])
    assert detail is not None
    assert detail["sources"]
    related = await service.related(saved["id"])
    assert related is not None
    difficulty = await service.difficulty(saved["id"])
    assert difficulty is not None
    clustered = await service.run_clustering()
    assert clustered["cluster_count"] >= 1
    rerun = await service.run_clustering()
    assert rerun["cluster_count"] == clustered["cluster_count"]
    clusters = await service.list_clusters()
    topics = await service.list_topics()
    assert clusters["count"] == clustered["cluster_count"]
    assert topics["count"] == clustered["cluster_count"]

    store = get_store()
    pages_before = len(await store.list_pages())
    domains_before = len(await store.list_domains())
    urls_before = len(await store.list_urls())
    deleted = await service.delete_keyword(saved["id"])
    assert deleted is True
    assert await service.get_keyword(saved["id"]) is None
    assert len(await store.list_pages()) == pages_before
    assert len(await store.list_domains()) == domains_before
    assert len(await store.list_urls()) == urls_before


@pytest.mark.asyncio
async def test_invalid_domain_and_seed_raise():
    service = get_keywords_explorer_service()
    with pytest.raises(KeywordsExplorerError):
        await service.discover_domain("???")
    with pytest.raises(KeywordsExplorerError):
        await service.discover_seed("   ")


def test_api_invalid_input_and_empty_results(client):
    reset_keyword_repository()
    health = client.get("/api/v1/keywords-explorer/health")
    assert health.status_code == 200
    invalid = client.post("/api/module-01/keywords/discover/domain", json={"domain": "not a domain"})
    assert invalid.status_code == 400
    missing = client.post("/api/module-01/keywords/discover/domain", json={})
    assert missing.status_code == 422
    empty = client.post("/api/module-01/keywords/discover/domain", json={"domain": "nowhere.example"})
    assert empty.status_code == 200
    body = empty.json()
    assert body["status"] == "no_crawler_data"
    missing_keyword = client.get("/api/module-01/keywords/does-not-exist")
    assert missing_keyword.status_code == 404


def test_api_discover_manage_and_delete(client):
    reset_keyword_repository()
    reset_keywords_explorer_service()

    async def _seed() -> None:
        await seed_coffee_site()

    asyncio.run(_seed())
    discovered = client.post(
        "/api/module-01/keywords/discover/domain",
        json={"domain": "https://coffee.example"},
    )
    assert discovered.status_code == 200
    payload = discovered.json()
    assert payload["status"] == "ok"
    assert payload["keywords"]
    keyword_id = payload["keywords"][0]["id"]
    listed = client.get("/api/module-01/keywords", params={"q": "coffee", "limit": 10, "offset": 0})
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
    detail = client.get(f"/api/module-01/keywords/{keyword_id}")
    assert detail.status_code == 200
    assert detail.json()["search_volume"] is None
    related = client.get(f"/api/module-01/keywords/{keyword_id}/related")
    assert related.status_code == 200
    difficulty = client.get(f"/api/module-01/keywords/{keyword_id}/difficulty")
    assert difficulty.status_code == 200
    assert 0 <= difficulty.json()["difficulty"] <= 100
    clustered = client.post("/api/module-01/keywords/clustering/run", json={"threshold": 0.35})
    assert clustered.status_code == 200
    clusters = client.get("/api/module-01/keywords/clusters")
    topics = client.get("/api/module-01/keywords/topics")
    assert clusters.status_code == 200
    assert topics.status_code == 200
    deleted = client.delete(f"/api/module-01/keywords/{keyword_id}")
    assert deleted.status_code == 200
    assert deleted.json()["crawler_records_deleted"] is False
    missing = client.get(f"/api/module-01/keywords/{keyword_id}")
    assert missing.status_code == 404
