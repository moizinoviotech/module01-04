"""Shared pytest fixtures for crawler tests."""
from __future__ import annotations

import os

os.environ["USE_MEMORY_STORE"] = "true"
os.environ["DEBUG"] = "true"
os.environ["ENABLE_DEV_FIXTURES"] = "true"
os.environ["KEYWORD_DISCOVERY_AUTO_CRAWL"] = "false"
os.environ["SERP_API_KEY"] = ""
os.environ["SERPAPI_API_KEY"] = ""
os.environ["MAPS_RANK_API_KEY"] = ""
os.environ["MAPS_RANK_PROVIDER"] = ""
os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"] = ""
os.environ["GOOGLE_ADS_CLIENT_ID"] = ""
os.environ["GOOGLE_ADS_CLIENT_SECRET"] = ""
os.environ["GOOGLE_ADS_REFRESH_TOKEN"] = ""
os.environ["GOOGLE_ADS_CUSTOMER_ID"] = ""
os.environ["AI_SEARCH_API_KEY"] = ""
os.environ["AI_SEARCH_PROVIDER"] = ""
os.environ["GSC_CLIENT_ID"] = ""
os.environ["GSC_CLIENT_SECRET"] = ""
os.environ["GSC_REFRESH_TOKEN"] = ""
os.environ["GSC_SITE_URL"] = ""
os.environ["GSC_SERVICE_ACCOUNT_FILE"] = ""
os.environ["GSC_SERVICE_ACCOUNT_JSON"] = ""
os.environ["GA_CLIENT_ID"] = ""
os.environ["GA_CLIENT_SECRET"] = ""
os.environ["GA_REFRESH_TOKEN"] = ""
os.environ["GA_PROPERTY_ID"] = ""
os.environ["GA_SERVICE_ACCOUNT_FILE"] = ""
os.environ["GA_SERVICE_ACCOUNT_JSON"] = ""
os.environ["GA_API_KEY"] = ""
os.environ["DATAFORSEO_LOGIN"] = ""
os.environ["DATAFORSEO_PASSWORD"] = ""
os.environ["DATAFORSEO_API_KEY"] = ""
os.environ["DATAFORSEO_TOKEN"] = ""
os.environ["AHREFS_API_KEY"] = ""
os.environ["AHREFS_TOKEN"] = ""
os.environ["HREFS_API_KEY"] = ""
os.environ.setdefault("JWT_SECRET", "test-secret-for-crawler-tests")
os.environ.setdefault("CRAWLER_ADMIN_SECRET", "test-crawler-admin-secret")

import pytest
from fastapi.testclient import TestClient

from features.global_crawler.crawler import reset_global_crawler
from features.site_audit.crawler import reset_site_audit_crawler
from shared.crawler.fetcher import MappingFetcher
from shared.crawler.models import FetchResult
from shared.crawler.runtime import reset_runtime, set_fetcher, set_renderer, set_resolver
from shared.crawler.store import get_store
from shared.security.authentication import create_access_token


PUBLIC_RESOLVER = lambda hostname: ["1.1.1.1"]  # noqa: E731


class DisabledRenderer:
    """Keep unit tests on HTTP fixtures unless a test installs a real renderer."""

    async def render(self, url: str, *, user_agent: str) -> FetchResult:
        del user_agent
        return FetchResult(
            requested_url=url,
            final_url=url,
            status_code=None,
            error="renderer_disabled_in_test",
        )

    async def aclose(self) -> None:
        return None


@pytest.fixture(autouse=True)
def isolated_crawler_runtime():
    reset_runtime()
    reset_global_crawler()
    reset_site_audit_crawler()
    set_resolver(PUBLIC_RESOLVER)
    set_renderer(DisabledRenderer())
    yield
    reset_runtime()
    reset_global_crawler()
    reset_site_audit_crawler()


@pytest.fixture
def store():
    return get_store()


@pytest.fixture
def example_site() -> dict:
    return {
        "https://example.com/robots.txt": {
            "status_code": 200,
            "content_type": "text/plain",
            "content": "User-agent: *\nAllow: /\nCrawl-delay: 0\nSitemap: https://example.com/sitemap.xml\n",
        },
        "https://example.com/sitemap.xml": {
            "status_code": 200,
            "content_type": "application/xml",
            "content": """<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <url><loc>https://example.com/</loc></url>
              <url><loc>https://example.com/about</loc></url>
            </urlset>
            """,
        },
        "https://example.com/": {
            "status_code": 200,
            "content_type": "text/html; charset=utf-8",
            "content": """
            <html>
              <head>
                <title>Example Home</title>
                <meta name="description" content="Home page">
                <link rel="canonical" href="https://example.com/">
              </head>
              <body>
                <h1>Welcome</h1>
                <a href="/about">About</a>
                <a href="https://other.test/out">External</a>
                <img src="/logo.png" alt="Logo">
              </body>
            </html>
            """,
        },
        "https://example.com/about": {
            "status_code": 200,
            "content_type": "text/html; charset=utf-8",
            "content": """
            <html>
              <head><title>About</title></head>
              <body>
                <h1>About us</h1>
                <a href="/">Home</a>
                <img src="/team.png">
              </body>
            </html>
            """,
        },
        "https://other.test/robots.txt": {
            "status_code": 404,
            "content_type": "text/plain",
            "content": "missing",
        },
        "https://other.test/out": {
            "status_code": 200,
            "content_type": "text/html",
            "content": "<html><head><title>Other</title></head><body><h1>Other</h1></body></html>",
        },
        "https://other.test/sitemap.xml": {
            "status_code": 404,
            "content_type": "text/plain",
            "content": "missing",
        },
    }


@pytest.fixture
def mapping_fetcher(example_site):
    fetcher = MappingFetcher(example_site, resolver=PUBLIC_RESOLVER)
    set_fetcher("global", fetcher)
    set_fetcher("audit", fetcher)
    return fetcher


@pytest.fixture
async def seeded_project(store):
    user = await store.upsert_user({"id": "user-1", "email": "owner@example.com"})
    other = await store.upsert_user({"id": "user-2", "email": "other@example.com"})
    project = await store.upsert_project(
        {
            "id": "project-1",
            "owner_id": user["id"],
            "name": "Example",
            "root_url": "https://example.com/",
        }
    )
    return {"user": user, "other": other, "project": project}


@pytest.fixture
def auth_header(seeded_project):
    token = create_access_token(seeded_project["user"]["id"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def other_auth_header(seeded_project):
    token = create_access_token(seeded_project["other"]["id"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def client():
    from main import app

    with TestClient(app) as test_client:
        yield test_client
