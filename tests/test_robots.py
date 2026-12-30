"""Tests for robots.txt parsing, crawl-delay, and fallbacks."""
from shared.crawler.robots import parse_robots_txt, policy_for_status


ROBOTS = """
User-agent: *
Disallow: /private
Crawl-delay: 2

User-agent: SEOPlatformBot
Disallow: /secret
Allow: /secret/public
Crawl-delay: 5
Sitemap: https://example.com/sitemap.xml
"""


def test_specific_agent_rules_override_wildcard():
    policy = parse_robots_txt(ROBOTS, "SEOPlatformBot")
    assert policy.can_fetch("https://example.com/secret") is False
    assert policy.can_fetch("https://example.com/secret/public") is True
    assert policy.can_fetch("https://example.com/private") is True
    assert policy.crawl_delay() == 5
    assert "https://example.com/sitemap.xml" in policy.sitemaps


def test_wildcard_group_used_when_agent_missing():
    policy = parse_robots_txt(ROBOTS, "SEOPlatformSiteAudit")
    assert policy.can_fetch("https://example.com/private") is False
    assert policy.can_fetch("https://example.com/public") is True
    assert policy.crawl_delay() == 2


def test_empty_disallow_allows_all():
    policy = parse_robots_txt("User-agent: *\nDisallow:\n", "SEOPlatformBot")
    assert policy.can_fetch("https://example.com/anything") is True


def test_missing_robots_allows_and_server_error_is_temporary():
    missing = policy_for_status(404, "SEOPlatformBot")
    failed = policy_for_status(503, "SEOPlatformBot")
    assert missing.fetch_state == "not_found"
    assert missing.can_fetch("https://example.com/") is True
    assert failed.fetch_state == "temporarily_unavailable"
    assert failed.can_fetch("https://example.com/") is False
    assert failed.deny_all is False
