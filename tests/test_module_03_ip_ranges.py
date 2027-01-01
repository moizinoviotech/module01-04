"""Official crawler IP-range verification tests for AH-M03."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import modules.module_03_technical_audit.bot_analytics.verify as verify_module
from modules.module_03_technical_audit.bot_analytics.ip_ranges import (
    ip_in_cidrs,
    parse_prefix_payload,
    reset_range_cache,
    seed_memory_ranges,
)
from modules.module_03_technical_audit.bot_analytics.repository import reset_bot_repository
from modules.module_03_technical_audit.bot_analytics.service import reset_bot_service
from modules.module_03_technical_audit.bot_analytics.verify import clear_dns_cache

GOOGLE_IP = "66.249.66.1"
GOOGLE_CIDR = "66.249.66.0/27"
GOOGLE_IPV6 = "2001:4860:4801:10::1"
GOOGLE_IPV6_CIDR = "2001:4860:4801:10::/64"
OPENAI_IP = "74.7.241.10"
OPENAI_CIDR = "74.7.241.0/25"
OUTSIDE_IP = "203.0.113.50"
GOOGLE_UA = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
GPTBOT_UA = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.4; +https://openai.com/gptbot"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stale() -> str:
    return (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()


def seed_google(refreshed_at: str | None = None) -> None:
    stamp = refreshed_at or _now()
    seed_memory_ranges(
        [
            {
                "provider": "Google",
                "crawler_name": "Googlebot",
                "cidr": GOOGLE_CIDR,
                "source_url": "https://developers.google.com/static/crawling/ipranges/common-crawlers.json",
                "refreshed_at": stamp,
            },
            {
                "provider": "Google",
                "crawler_name": "Googlebot",
                "cidr": GOOGLE_IPV6_CIDR,
                "source_url": "https://developers.google.com/static/crawling/ipranges/common-crawlers.json",
                "refreshed_at": stamp,
            },
        ]
    )


def seed_openai() -> None:
    seed_memory_ranges(
        [
            {
                "provider": "OpenAI",
                "crawler_name": "GPTBot",
                "cidr": OPENAI_CIDR,
                "source_url": "https://openai.com/gptbot.json",
                "refreshed_at": _now(),
            }
        ]
    )


@pytest.fixture(autouse=True)
def isolated_ranges(monkeypatch):
    reset_bot_repository()
    reset_bot_service()
    reset_range_cache()
    clear_dns_cache()

    async def no_ptr(ip: str):
        return None

    async def no_forward(hostname: str):
        return []

    monkeypatch.setattr(verify_module, "_ptr_lookup", no_ptr)
    monkeypatch.setattr(verify_module, "_forward_lookup", no_forward)
    yield
    reset_range_cache()


def test_parse_official_prefix_json():
    cidrs = parse_prefix_payload(
        {"prefixes": [{"ipv4Prefix": GOOGLE_CIDR}, {"ipv6Prefix": GOOGLE_IPV6_CIDR}]}
    )
    assert GOOGLE_CIDR in cidrs
    assert GOOGLE_IPV6_CIDR in cidrs


def test_cidr_matching_ipv4_and_ipv6():
    assert ip_in_cidrs(GOOGLE_IP, [GOOGLE_CIDR]) == GOOGLE_CIDR
    assert ip_in_cidrs(GOOGLE_IPV6, [GOOGLE_IPV6_CIDR]) == GOOGLE_IPV6_CIDR
    assert ip_in_cidrs(OUTSIDE_IP, [GOOGLE_CIDR]) is None
    assert ip_in_cidrs("not-an-ip", [GOOGLE_CIDR]) is None


@pytest.mark.asyncio
async def test_valid_google_ip_verifies_from_official_range():
    seed_google()
    result = await verify_module.verify_request(GOOGLE_IP, GOOGLE_UA)
    assert result["group"] == "verified"
    assert result["verified_bot"] == "Googlebot"
    assert result["verification_method"] == "ip_range"
    assert result["matched_cidr"] == GOOGLE_CIDR
    assert result["provider"] == "Google"


@pytest.mark.asyncio
async def test_invalid_google_ip_is_not_automatically_spoofed():
    seed_google()
    result = await verify_module.verify_request(OUTSIDE_IP, GOOGLE_UA)
    assert result["group"] == "unverified"
    assert result["claimed_bot"] == "Googlebot"
    assert result["ip_range_status"] == "not_in_published_range"
    assert result["verified_bot"] is None


@pytest.mark.asyncio
async def test_valid_openai_gptbot_ip():
    seed_openai()
    result = await verify_module.verify_request(OPENAI_IP, GPTBOT_UA)
    assert result["group"] == "verified"
    assert result["verified_bot"] == "GPTBot"
    assert result["matched_cidr"] == OPENAI_CIDR
    assert result["provider"] == "OpenAI"


@pytest.mark.asyncio
async def test_google_ipv6_range_match():
    seed_google()
    result = await verify_module.verify_request(GOOGLE_IPV6, GOOGLE_UA)
    assert result["group"] == "verified"
    assert result["matched_cidr"] == GOOGLE_IPV6_CIDR


@pytest.mark.asyncio
async def test_dns_success_still_verifies_without_range_cache(monkeypatch):
    async def ptr(ip: str):
        return "crawl-66-249-66-1.googlebot.com"

    async def forward(hostname: str):
        return [GOOGLE_IP]

    monkeypatch.setattr(verify_module, "_ptr_lookup", ptr)
    monkeypatch.setattr(verify_module, "_forward_lookup", forward)
    result = await verify_module.verify_request(GOOGLE_IP, GOOGLE_UA)
    assert result["group"] == "verified"
    assert result["dns_status"] == "ptr_and_forward_confirmed"
    assert result["verification_method"] == "dns"


@pytest.mark.asyncio
async def test_dns_mismatch_is_spoofed(monkeypatch):
    async def ptr(ip: str):
        return "crawl.example-cloud.test"

    monkeypatch.setattr(verify_module, "_ptr_lookup", ptr)
    result = await verify_module.verify_request(OUTSIDE_IP, GOOGLE_UA)
    assert result["group"] == "spoofed"
    assert result["reason"] == "ptr_domain_mismatch"


@pytest.mark.asyncio
async def test_missing_range_data_stays_unverified():
    result = await verify_module.verify_request(GOOGLE_IP, GOOGLE_UA)
    assert result["group"] == "unverified"
    assert result["ip_range_status"] == "unavailable"


@pytest.mark.asyncio
async def test_stale_cache_can_still_match_but_is_marked_stale():
    seed_google(_stale())
    result = await verify_module.verify_request(GOOGLE_IP, GOOGLE_UA)
    assert result["group"] == "verified"
    assert result["ip_range_status"] == "stale_match"


@pytest.mark.asyncio
async def test_unknown_crawler_stays_unverified():
    seed_google()
    result = await verify_module.verify_request(GOOGLE_IP, "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
    assert result["group"] == "unverified"
    assert result["claimed_bot"] is None
    assert result["reason"] == "unclaimed_bot"


@pytest.mark.asyncio
async def test_spoofed_user_agent_claim_from_foreign_ptr(monkeypatch):
    seed_google()

    async def ptr(ip: str):
        return "bot.attacker.example"

    monkeypatch.setattr(verify_module, "_ptr_lookup", ptr)
    result = await verify_module.verify_request(OUTSIDE_IP, GOOGLE_UA)
    assert result["group"] == "spoofed"
    assert result["claimed_bot"] == "Googlebot"
    assert result["verified_bot"] is None
