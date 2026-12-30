"""Tests for HTTP fetching, redirects, and safety revalidation."""
import httpx
import pytest

from shared.crawler.fetcher import HttpFetcher


def public_resolver(hostname: str) -> list[str]:
    return ["1.1.1.1"]


def handler_factory(routes: dict[str, httpx.Response]):
    def handler(request: httpx.Request) -> httpx.Response:
        key = str(request.url)
        if key not in routes:
            return httpx.Response(404, text="missing")
        return routes[key]

    return handler


@pytest.mark.asyncio
async def test_fetcher_reads_html_and_follows_redirects():
    routes = {
        "https://example.com/start": httpx.Response(
            302, headers={"Location": "https://example.com/final"}
        ),
        "https://example.com/final": httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text="<html><title>Final</title></html>",
        ),
    }
    fetcher = HttpFetcher(
        user_agent="SEOPlatformBot/1.0",
        resolver=public_resolver,
        transport=httpx.MockTransport(handler_factory(routes)),
        retry_backoff_seconds=0,
    )
    try:
        result = await fetcher.fetch("https://example.com/start")
    finally:
        await fetcher.aclose()
    assert result.status_code == 200
    assert result.final_url == "https://example.com/final"
    assert result.redirect_chain[0]["status_code"] == 302
    assert "Final" in result.text


@pytest.mark.asyncio
async def test_fetcher_rejects_redirect_to_private_ip():
    def resolver(hostname: str) -> list[str]:
        if hostname == "internal.example":
            return ["10.0.0.8"]
        return ["1.1.1.1"]

    routes = {
        "https://example.com/start": httpx.Response(
            302, headers={"Location": "https://internal.example/secret"}
        )
    }
    fetcher = HttpFetcher(
        user_agent="SEOPlatformBot/1.0",
        resolver=resolver,
        transport=httpx.MockTransport(handler_factory(routes)),
        retry_backoff_seconds=0,
    )
    try:
        result = await fetcher.fetch("https://example.com/start")
    finally:
        await fetcher.aclose()
    assert result.blocked_reason == "ssrf_blocked"


@pytest.mark.asyncio
async def test_fetcher_rejects_executable_content_types():
    routes = {
        "https://example.com/file.exe": httpx.Response(
            200,
            headers={"Content-Type": "application/octet-stream"},
            content=b"MZ",
        )
    }
    fetcher = HttpFetcher(
        user_agent="SEOPlatformBot/1.0",
        resolver=public_resolver,
        transport=httpx.MockTransport(handler_factory(routes)),
        retry_backoff_seconds=0,
    )
    try:
        result = await fetcher.fetch("https://example.com/file.exe")
    finally:
        await fetcher.aclose()
    assert result.blocked_reason == "unsupported_content_type"


@pytest.mark.asyncio
async def test_fetcher_limits_redirect_count():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://example.com/loop"})

    fetcher = HttpFetcher(
        user_agent="SEOPlatformBot/1.0",
        resolver=public_resolver,
        transport=httpx.MockTransport(handler),
        max_redirects=2,
        retry_backoff_seconds=0,
    )
    try:
        result = await fetcher.fetch("https://example.com/loop")
    finally:
        await fetcher.aclose()
    assert result.error in {"redirect_loop", "too_many_redirects"}
