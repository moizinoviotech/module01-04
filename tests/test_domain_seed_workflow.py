"""Domain and seed discovery workflow tests for Module 01 Keywords Explorer."""
from __future__ import annotations

import asyncio

import pytest

from modules.module_01_keyword_research.keywords_explorer.crawler_integration.data_processor import html_to_text
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import set_keyword_url_finder
from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import discover_keywords_from_pages
from modules.module_01_keyword_research.keywords_explorer.keyword_verify import filter_verified_keywords
from modules.module_01_keyword_research.keywords_explorer.repository import get_keyword_repository, reset_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.service import (
    KeywordsExplorerError,
    get_keywords_explorer_service,
    reset_keywords_explorer_service,
    sort_keyword_rows,
    validate_metric_ranges,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    domain_matches,
    parse_domain_input,
    token_variants,
)
from modules.module_01_keyword_research.shared_services.service import (
    get_keyword_research_service,
    reset_keyword_research_service,
)
from shared.crawler.fetcher import MappingFetcher
from shared.crawler.runtime import set_fetcher
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_workflow():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_keyword_research_service()
    set_keyword_url_finder(None)
    yield
    set_keyword_url_finder(None)
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_keyword_research_service()


async def seed_page(*, url: str, hostname: str, title: str, html: str, headings: dict | None = None, crawl_status: str = "fetched_successfully") -> dict:
    store = get_store()
    domain = await store.upsert_domain(hostname, url_count=1)
    url_row = await store.upsert_url(
        url,
        hostname=hostname,
        scheme="https",
        domain_id=domain["id"],
        crawl_status=crawl_status,
    )
    page = None
    if crawl_status == "fetched_successfully":
        page = await store.upsert_page(
            url_row["id"],
            http_status=200,
            title=title,
            meta_description=title,
            final_url=url,
            html=html,
            headings=headings or {"h1": [title]},
        )
    return {"domain": domain, "url": url_row, "page": page}


def test_parse_domain_input_supports_urls_paths_and_subdomains():
    parsed = parse_domain_input("https://www.brand.example/global/")
    assert parsed["hostname"] == "www.brand.example"
    assert parsed["root_domain"] == "brand.example"
    assert parsed["path"] == "/global"
    assert parsed["include_subdomains"] is True
    subdomain = parse_domain_input("https://shop.brand.example/catalog")
    assert subdomain["hostname"] == "shop.brand.example"
    assert subdomain["include_subdomains"] is False
    assert parse_domain_input("not a domain") is None
    assert domain_matches("www.brand.example", "brand.example")
    assert domain_matches("shop.brand.example", "brand.example", include_subdomains=True)
    assert not domain_matches("shop.brand.example", "brand.example", include_subdomains=False)


def test_html_noise_is_removed_from_navigation_and_footer():
    text = html_to_text(
        """
        <html><body>
          <nav>Home Shop Login Menu</nav>
          <header>Brand header</header>
          <main><h1>Gaming laptop deals</h1><p>Compare gaming laptop battery life.</p></main>
          <footer>Privacy cookies footer links</footer>
        </body></html>
        """
    )
    assert "gaming laptop" in text.lower()
    assert "privacy cookies" not in text.lower()
    assert "home shop login" not in text.lower()


def test_metric_range_validation_rejects_inverted_bounds():
    with pytest.raises(KeywordsExplorerError):
        validate_metric_ranges(min_difficulty=40, max_difficulty=10)
    with pytest.raises(KeywordsExplorerError):
        validate_metric_ranges(min_volume=100, max_volume=10)
    with pytest.raises(KeywordsExplorerError):
        validate_metric_ranges(min_cpc=2, max_cpc=1)


def test_sort_keeps_null_metrics_last():
    rows = [
        {"normalized_keyword": "alpha", "difficulty": None, "search_volume": None, "cpc": None, "relevance_score": 10},
        {"normalized_keyword": "beta", "difficulty": 20, "search_volume": 50, "cpc": 1.2, "relevance_score": 40},
        {"normalized_keyword": "gamma", "difficulty": 5, "search_volume": 10, "cpc": 0.4, "relevance_score": 25},
    ]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "keyword")] == ["alpha", "beta", "gamma"]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "-keyword")] == ["gamma", "beta", "alpha"]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "-difficulty")] == ["beta", "gamma", "alpha"]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "search_volume")] == ["gamma", "beta", "alpha"]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "-cpc")] == ["beta", "gamma", "alpha"]
    assert [row["normalized_keyword"] for row in sort_keyword_rows(rows, "-relevance")] == ["beta", "gamma", "alpha"]


@pytest.mark.asyncio
async def test_domain_discovery_uses_indexed_pages_and_diagnoses_missing_domains():
    await seed_page(
        url="https://www.brand.example/global",
        hostname="www.brand.example",
        title="Brand smartphones and laptops",
        html="<html><body><nav>Menu Shop</nav><h1>Brand smartphones</h1><p>Compare brand smartphones and gaming laptop models.</p></body></html>",
        headings={"h1": ["Brand smartphones"], "h2": ["Gaming laptop models"]},
    )
    await seed_page(
        url="https://shop.brand.example/laptops",
        hostname="shop.brand.example",
        title="Shop brand laptops",
        html="<html><body><h1>Shop brand laptops</h1><p>Buy brand laptops online.</p></body></html>",
    )
    store = get_store()
    domain = await store.upsert_domain("queued.example", url_count=1)
    await store.upsert_url(
        "https://queued.example/",
        hostname="queued.example",
        scheme="https",
        domain_id=domain["id"],
        crawl_status="pending",
    )

    service = get_keywords_explorer_service()
    discovered = await service.discover_domain("https://www.brand.example/global/")
    assert discovered["status"] == "ok"
    assert discovered["root_domain"] == "brand.example"
    assert discovered["start_url"]
    assert discovered["pages_examined"] >= 1
    assert discovered["keywords"]
    assert all(item["search_volume"] is None and item["cpc"] is None for item in discovered["keywords"])
    assert any("smartphone" in item["normalized_keyword"] or "laptop" in item["normalized_keyword"] for item in discovered["keywords"])
    extracted = discover_keywords_from_pages(await service.adapter.pages_for_domain("www.brand.example", include_subdomains=True))
    assert extracted

    missing = await service.discover_domain("https://www.missing.example/global")
    assert missing["status"] == "no_crawler_data"
    assert missing["keywords"] == []
    assert missing["crawler_inspection"]["domain_in_crawler"] is False
    assert "not present in the crawler database" in missing["message"]
    assert "will crawl this domain" in missing["message"]

    queued = await service.discover_domain("queued.example")
    assert queued["status"] == "no_crawler_data"
    assert queued["crawler_inspection"]["domain_in_crawler"] is True
    assert queued["crawler_inspection"]["url_count"] >= 1
    assert queued["crawler_inspection"]["page_count"] == 0
    assert "successfully processed page" in queued["message"]


@pytest.mark.asyncio
async def test_seed_discovery_returns_crawler_keywords_without_generated_fakes():
    await seed_page(
        url="https://compute.example/quantum",
        hostname="compute.example",
        title="Quantum computing research",
        html="<html><body><h1>Quantum computing</h1><p>How to start quantum computing with qubits. Best quantum computing guides.</p></body></html>",
        headings={"h1": ["Quantum computing"], "h2": ["How to start quantum computing"]},
    )
    discovered = await get_keywords_explorer_service().discover_seed("quantum computing")
    assert discovered["status"] == "ok"
    assert discovered["generated_suggestions"] == []
    assert discovered["discovered_keywords"]
    assert discovered["suggestion_source"] == "indexed_crawler_content"
    assert discovered["matching"]
    unmatched = await get_keywords_explorer_service().discover_seed("running shoes")
    assert unmatched["status"] == "no_crawler_data"
    assert unmatched["discovered_keywords"]
    assert unmatched["discovered_keywords"][0]["normalized_keyword"] == "running shoes"
    assert unmatched["matching"]
    assert unmatched["questions"] == []
    assert unmatched["related"] == []
    assert "Indexed domains:" in unmatched["message"]
    assert unmatched["seed_keyword"]["search_volume"] is None
    related = await get_keyword_research_service().magic_tool(query="running shoes", mode="related")
    assert related["items"] == []
    questions = await get_keyword_research_service().magic_tool(query="running shoes", mode="questions")
    assert questions["items"] == []


@pytest.mark.asyncio
async def test_seed_plural_content_match_returns_keywords():
    await seed_page(
        url="https://phones.example/smartphones",
        hostname="phones.example",
        title="Best smartphones 2026",
        html="<html><body><h1>Best smartphones</h1><p>Compare smartphones battery life and smartphone cameras.</p></body></html>",
        headings={"h1": ["Best smartphones"]},
    )
    discovered = await get_keywords_explorer_service().discover_seed("smartphones")
    assert discovered["status"] == "ok"
    assert discovered["pages_matched"] >= 1
    assert discovered["discovered_keywords"]
    names = {item["normalized_keyword"] for item in discovered["discovered_keywords"]}
    assert any("smartphone" in name for name in names)


@pytest.mark.asyncio
async def test_domain_discovery_filters_generic_cta_keywords():
    await seed_page(
        url="https://www.brand.example/",
        hostname="www.brand.example",
        title="Brand smartphones",
        html="<html><body><h1>Brand smartphones</h1><p>Buy Brand smartphones in the store. Watch now.</p></body></html>",
        headings={"h1": ["Brand smartphones"]},
    )
    discovered = await get_keywords_explorer_service().discover_domain("https://www.brand.example/")
    names = [item["normalized_keyword"] for item in discovered["keywords"]]
    assert names
    assert names[0] not in {"buy", "store", "watch"}
    assert "buy" not in names
    assert "store" not in names
    assert "watch" not in names


def test_glass_variants_are_safe_whole_token_matches():
    assert "eyeglasses" in token_variants("glasses")
    assert "glass" in token_variants("glasses")
    assert "interpretation" not in token_variants("erp")


@pytest.mark.asyncio
async def test_seed_matches_eyeglass_content_variants():
    await seed_page(
        url="https://optics.example/frames",
        hostname="optics.example",
        title="Prescription eyeglasses guide",
        html="<html><body><h1>Prescription eyeglasses</h1><p>Compare eyeglasses frames and lens coatings.</p></body></html>",
        headings={"h1": ["Prescription eyeglasses"]},
    )
    adapter = get_keywords_explorer_service().adapter
    matched = await adapter.pages_matching_seed("glasses")
    assert matched
    discovered = await get_keywords_explorer_service().discover_seed("glasses")
    assert discovered["status"] == "ok"
    assert discovered["pages_matched"] >= 1
    names = {item["normalized_keyword"] for item in discovered["discovered_keywords"]}
    assert any("eyeglass" in name or "glass" in name for name in names)


@pytest.mark.asyncio
async def test_domain_and_seed_together_use_domain_pages_only():
    await seed_page(
        url="https://apple.example/iphone",
        hostname="apple.example",
        title="Apple iPhone",
        html="<html><body><h1>Apple iPhone</h1><p>Apple iPhone camera and battery.</p></body></html>",
        headings={"h1": ["Apple iPhone"]},
    )
    await seed_page(
        url="https://python.example/docs",
        hostname="python.example",
        title="Python docs",
        html="<html><body><h1>Python docs</h1><p>Python tutorial for beginners.</p></body></html>",
        headings={"h1": ["Python docs"]},
    )
    discovered = await get_keywords_explorer_service().discover_seed("python", domain="apple.example")
    assert discovered["status"] == "no_crawler_data"
    assert discovered["discovered_keywords"][0]["normalized_keyword"] == "python"
    assert discovered["related"] == []
    matched = await get_keywords_explorer_service().discover_seed("python", domain="python.example")
    assert matched["status"] == "ok"
    assert matched["pages_matched"] >= 1
    missing = await get_keywords_explorer_service().discover_seed("glasses", domain="https://www.mi.com/global")
    assert missing["status"] == "no_crawler_data"
    assert "not present in the crawler database" in missing["message"]
    assert missing["discovered_keywords"][0]["normalized_keyword"] == "glasses"


@pytest.mark.asyncio
async def test_refresh_preserves_volume_and_avoids_duplicate_keywords():
    saved = await get_keywords_explorer_service().save_keyword("cloud hosting")
    repo = get_keyword_repository()
    repo.keywords[saved["id"]]["search_volume"] = 1200
    repo.keywords[saved["id"]]["cpc"] = 3.4
    metrics = repo.metrics[saved["id"]]
    metrics["search_volume"] = 1200
    metrics["cpc"] = 3.4
    before = len(repo.keywords)
    refreshed = await get_keywords_explorer_service().refresh_saved_keywords()
    assert refreshed["count"] == before
    item = next(row for row in refreshed["items"] if row["id"] == saved["id"])
    assert item["search_volume"] == 1200
    assert item["cpc"] == 3.4
    again = await get_keywords_explorer_service().save_keyword("cloud hosting")
    assert again["id"] == saved["id"]
    assert len(repo.keywords) == before


def test_api_filters_sort_refresh_and_range_validation(client):
    reset_keyword_repository()
    reset_keywords_explorer_service()

    async def _seed() -> None:
        await seed_page(
            url="https://gear.example/laptops",
            hostname="gear.example",
            title="Gaming laptop reviews",
            html="<html><body><h1>Gaming laptop reviews</h1><p>Best gaming laptop for students. How to choose a gaming laptop.</p></body></html>",
            headings={"h1": ["Gaming laptop reviews"]},
        )

    asyncio.run(_seed())
    discovered = client.post(
        "/api/module-01/keywords/discover/domain",
        json={"domain": "https://gear.example/laptops"},
    )
    assert discovered.status_code == 200
    payload = discovered.json()
    assert payload["status"] == "ok"
    assert payload["keywords"]
    assert payload["page_keywords"]

    invalid_range = client.get("/api/module-01/keywords", params={"min_volume": 50, "max_volume": 10})
    assert invalid_range.status_code == 400

    listed = client.get("/api/module-01/keywords", params={"sort": "-keyword", "limit": 50})
    assert listed.status_code == 200
    names = [item["normalized_keyword"] for item in listed.json()["items"]]
    assert names == sorted(names, reverse=True)

    volume_filter = client.get("/api/module-01/keywords", params={"min_volume": 1})
    assert volume_filter.status_code == 200
    assert volume_filter.json()["total"] == 0

    treated = client.get(
        "/api/module-01/keywords",
        params={"max_volume": 0, "treat_null_as_zero": True},
    )
    assert treated.status_code == 200
    assert treated.json()["total"] >= 1
    assert all(item["search_volume"] is None for item in treated.json()["items"])

    seed = client.post("/api/module-01/keywords/discover/seed", json={"keyword": "gaming laptop"})
    assert seed.status_code == 200
    seed_payload = seed.json()
    assert seed_payload["discovered_keywords"]
    assert seed_payload["generated_suggestions"] == []

    matching = client.get("/api/module-01/magic-tool", params={"q": "gaming laptop", "mode": "matching"})
    questions = client.get("/api/module-01/magic-tool", params={"q": "gaming laptop", "mode": "questions"})
    long_tail = client.get("/api/module-01/magic-tool", params={"q": "gaming laptop", "mode": "long_tail"})
    related = client.get("/api/module-01/magic-tool", params={"q": "gaming laptop", "mode": "related"})
    assert matching.status_code == questions.status_code == long_tail.status_code == related.status_code == 200

    refreshed = client.post("/api/module-01/keywords/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["status"] == "ok"
    ids = [item["id"] for item in refreshed.json()["items"]]
    assert len(ids) == len(set(ids))

    missing = client.post("/api/module-01/keywords/discover/domain", json={"domain": "https://www.absent.example/path"})
    assert missing.status_code == 200
    assert missing.json()["status"] == "no_crawler_data"
    assert missing.json()["keywords"] == []
    assert missing.json()["crawler_inspection"]["domain_in_crawler"] is False


def test_junk_apostrophe_ngrams_are_rejected():
    pages = [
        {
            "page_id": "laptop-1",
            "title": "Jacky's best laptop deals",
            "meta_description": "Jacky's best laptop deals",
            "headings": {"h1": ["Jacky's best laptop deals"]},
            "body_text": "Jacky's best laptop deals include gaming laptop battery life.",
        }
    ]
    names = {item["normalized_keyword"] for item in discover_keywords_from_pages(pages)}
    assert "s best laptop" not in names
    assert any("laptop" in name for name in names)


def test_verify_drops_keywords_absent_from_page_content():
    pages = [
        {
            "page_id": "py-1",
            "title": "Python docs",
            "meta_description": "Python language guide",
            "headings": {"h1": ["Python docs"]},
            "body_text": "Python tutorial for beginners.",
        }
    ]
    verified = filter_verified_keywords(
        [
            {"keyword": "python", "normalized_keyword": "python", "source_pages": [{"page_id": "py-1"}]},
            {"keyword": "unrelated gadget", "normalized_keyword": "unrelated gadget", "source_pages": [{"page_id": "py-1"}]},
        ],
        pages,
    )
    assert [item["normalized_keyword"] for item in verified] == ["python"]
    assert verified[0]["verified"] is True


@pytest.mark.asyncio
async def test_existing_seed_results_are_verified_against_page_content():
    await seed_page(
        url="https://python.example/docs",
        hostname="python.example",
        title="Python docs",
        html="<html><body><h1>Python docs</h1><p>Python tutorial for beginners and python packages.</p></body></html>",
        headings={"h1": ["Python docs"]},
    )
    discovered = await get_keywords_explorer_service().discover_seed("python")
    assert discovered["status"] == "ok"
    assert discovered["verified"] is True
    assert "searched_index" in discovered["pipeline"]
    assert "verified" in discovered["pipeline"]
    assert "crawled" not in discovered["pipeline"]
    names = {item["normalized_keyword"] for item in discovered["discovered_keywords"]}
    assert any("python" in name for name in names)
    assert all(item.get("search_volume") is None and item.get("cpc") is None for item in discovered["discovered_keywords"])


@pytest.mark.asyncio
async def test_missing_seed_crawls_keyword_urls_and_returns_verified_keywords(monkeypatch):
    monkeypatch.setenv("KEYWORD_DISCOVERY_AUTO_CRAWL", "true")
    mapping = {
        "https://optics.example/robots.txt": {
            "status_code": 200,
            "content_type": "text/plain",
            "content": "User-agent: *\nAllow: /\nCrawl-delay: 0\n",
        },
        "https://optics.example/sitemap.xml": {
            "status_code": 404,
            "content_type": "text/plain",
            "content": "missing",
        },
        "https://optics.example/glasses": {
            "status_code": 200,
            "content_type": "text/html; charset=utf-8",
            "content": """
            <html>
              <head>
                <title>Prescription glasses</title>
                <meta name="description" content="Compare glasses frames and glasses lenses.">
              </head>
              <body>
                <h1>Prescription glasses</h1>
                <p>Compare glasses frames, glasses lenses, and glasses coatings.</p>
              </body>
            </html>
            """,
        },
    }
    set_fetcher("global", MappingFetcher(mapping, resolver=lambda hostname: ["1.1.1.1"]))

    async def finder(keyword: str) -> list[str]:
        assert keyword == "glasses"
        return ["https://optics.example/glasses"]

    set_keyword_url_finder(finder)
    discovered = await get_keywords_explorer_service().discover_seed("glasses")
    assert discovered["status"] == "ok"
    assert "crawled" in discovered["pipeline"]
    assert "verified" in discovered["pipeline"]
    assert discovered["verified"] is True
    assert discovered["pages_matched"] >= 1
    assert discovered["crawl"]["started"] is True
    names = {item["normalized_keyword"] for item in discovered["discovered_keywords"]}
    assert any("glass" in name for name in names)
    assert all(item.get("search_volume") is None and item.get("cpc") is None for item in discovered["discovered_keywords"])


@pytest.mark.asyncio
async def test_missing_domain_seed_crawls_even_if_crawler_already_running(monkeypatch):
    from features.global_crawler.crawler import get_global_crawler

    monkeypatch.setenv("KEYWORD_DISCOVERY_AUTO_CRAWL", "true")
    mapping = {
        "https://www.cards.example/robots.txt": {
            "status_code": 200,
            "content_type": "text/plain",
            "content": "User-agent: *\nAllow: /\nCrawl-delay: 0\n",
        },
        "https://www.cards.example/sitemap.xml": {
            "status_code": 404,
            "content_type": "text/plain",
            "content": "missing",
        },
        "https://www.cards.example/us/en.html": {
            "status_code": 200,
            "content_type": "text/html; charset=utf-8",
            "content": """
            <html>
              <head>
                <title>Credit cards and debit cards</title>
                <meta name="description" content="Compare credit cards, debit cards, and prepaid cards.">
              </head>
              <body>
                <h1>Credit cards</h1>
                <p>Compare credit cards, debit cards, prepaid cards, and card rewards.</p>
              </body>
            </html>
            """,
        },
    }
    set_fetcher("global", MappingFetcher(mapping, resolver=lambda hostname: ["1.1.1.1"]))
    crawler = get_global_crawler()
    crawler.running = True

    async def release_running_flag() -> None:
        await asyncio.sleep(0.6)
        crawler.running = False

    release_task = asyncio.create_task(release_running_flag())
    try:
        discovered = await get_keywords_explorer_service().discover_seed(
            "cards",
            domain="https://www.cards.example/us/en.html",
        )
    finally:
        await release_task
        crawler.running = False

    assert discovered["status"] == "ok"
    assert "www.cards.example" in str(discovered["domain"])
    assert "crawled" in discovered["pipeline"]
    assert "verified" in discovered["pipeline"]
    assert discovered["verified"] is True
    assert discovered["pages_matched"] >= 1
    assert discovered["crawl"]["started"] is True
    assert discovered["crawl"]["queued_while_running"] is True
    names = {item["normalized_keyword"] for item in discovered["discovered_keywords"]}
    assert any("card" in name for name in names)
    assert all(item.get("search_volume") is None and item.get("cpc") is None for item in discovered["discovered_keywords"])
    hosts = {
        str(page.get("hostname") or "")
        for page in await get_keywords_explorer_service().adapter.pages_for_domain("www.cards.example", include_subdomains=True)
    }
    assert "www.cards.example" in hosts
