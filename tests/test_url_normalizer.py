"""Tests for URL normalization and duplicate keys."""
from shared.crawler.url_normalizer import (
    is_homepage,
    is_same_host,
    normalize_url,
    url_fingerprint,
)


def test_normalize_resolves_relative_and_strips_fragment():
    result = normalize_url("/About?utm_source=x#team", "https://Example.COM/blog/")
    assert result == "https://example.com/About"


def test_normalize_sorts_query_and_drops_tracking_params():
    result = normalize_url("https://example.com/search?b=2&utm_campaign=z&a=1&fbclid=abc")
    assert result == "https://example.com/search?a=1&b=2"


def test_normalize_strips_google_srsltid():
    result = normalize_url("https://ronin.pk/?srsltid=AY6E960j4_example")
    assert result == "https://ronin.pk/"


def test_normalize_rejects_non_http_and_credentials():
    assert normalize_url("mailto:hi@example.com") is None
    assert normalize_url("https://user:pass@example.com/") is None
    assert normalize_url("javascript:alert(1)") is None


def test_normalize_rejects_non_standard_ports():
    assert normalize_url("https://example.com:8443/admin") is None


def test_duplicate_urls_share_fingerprint():
    first = normalize_url("https://EXAMPLE.com:443/path/?b=2&a=1")
    second = normalize_url("https://example.com/path/?a=1&b=2")
    assert first == second
    assert url_fingerprint(first) == url_fingerprint(second)


def test_homepage_and_host_helpers():
    assert is_homepage("https://example.com/")
    assert is_same_host("https://blog.example.com/a", "example.com", include_subdomains=True)
    assert not is_same_host("https://blog.example.com/a", "example.com", include_subdomains=False)
