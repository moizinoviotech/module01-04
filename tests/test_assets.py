"""Tests for static asset caching and conditional request metadata."""
from shared.crawler.assets import AssetCache, is_asset_content_type
from shared.crawler.models import FetchResult


def test_asset_content_types_reject_executables():
    assert is_asset_content_type("text/css")
    assert is_asset_content_type("application/javascript")
    assert is_asset_content_type("image/png")
    assert not is_asset_content_type("application/x-msdownload")
    assert not is_asset_content_type("application/octet-stream")


def test_asset_cache_stores_validators_and_conditional_headers():
    cache = AssetCache(default_ttl_seconds=60)
    result = FetchResult(
        requested_url="https://example.com/app.css",
        final_url="https://example.com/app.css",
        status_code=200,
        headers={
            "content-type": "text/css",
            "etag": '"abc"',
            "last-modified": "Wed, 21 Oct 2015 07:28:00 GMT",
            "cache-control": "max-age=120",
        },
        content=b"body{color:red}",
        content_type="text/css",
    )
    cache.store_fetch("https://example.com/app.css", result)
    fresh = cache.get_fresh("https://example.com/app.css")
    assert fresh and fresh["fresh"] is True
    headers = cache.conditional_headers("https://example.com/app.css")
    assert headers["If-None-Match"] == '"abc"'
    assert "If-Modified-Since" in headers
