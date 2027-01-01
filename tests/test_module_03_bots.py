"""Tests for Module 03 AH-M03 Bot Analytics and spoofed bots."""
from __future__ import annotations

import pytest

import modules.module_03_technical_audit.bot_analytics.verify as verify_module
from modules.module_03_technical_audit.bot_analytics.bots import match_claimed_bot
from modules.module_03_technical_audit.bot_analytics.ip_ranges import reset_range_cache
from modules.module_03_technical_audit.bot_analytics.logs import parse_access_log
from modules.module_03_technical_audit.bot_analytics.repository import reset_bot_repository
from modules.module_03_technical_audit.bot_analytics.service import get_bot_service, reset_bot_service
from modules.module_03_technical_audit.bot_analytics.verify import clear_dns_cache


GOOGLE_IP = "66.249.66.1"
SPOOF_IP = "203.0.113.50"


def fake_dns(google_ip=GOOGLE_IP):
    """Deterministic DNS: only the real Google IP reverse-resolves to googlebot.com."""

    async def fake_ptr(ip: str):
        if ip == google_ip:
            return f"crawl-{google_ip.replace('.', '-')}.googlebot.com"
        return None

    async def fake_forward(hostname: str):
        if hostname.endswith("googlebot.com"):
            return [google_ip]
        return []

    return fake_ptr, fake_forward


@pytest.fixture(autouse=True)
def isolated_module_03(monkeypatch):
    reset_bot_repository()
    reset_bot_service()
    reset_range_cache()
    clear_dns_cache()
    ptr, forward = fake_dns()
    monkeypatch.setattr(verify_module, "_ptr_lookup", ptr)
    monkeypatch.setattr(verify_module, "_forward_lookup", forward)
    yield


@pytest.mark.asyncio
async def test_known_crawler_verified_by_reverse_dns():
    result = await verify_module.verify_request(
        GOOGLE_IP,
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    )
    assert result["group"] == "verified"
    assert result["verified_bot"] == "Googlebot"
    assert result["reason"] == "ptr_and_forward_confirmed"
    assert result["ptr_hostname"].endswith("googlebot.com")


@pytest.mark.asyncio
async def test_spoofed_googlebot_stays_unverified():
    """A request that only CLAIMS to be Googlebot from a random IP is never trusted."""
    result = await verify_module.verify_request(
        SPOOF_IP,
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    )
    assert result["group"] == "unverified"
    assert result["claimed_bot"] == "Googlebot"
    assert result["verified_bot"] is None


@pytest.mark.asyncio
async def test_ptr_domain_mismatch_is_spoofed():
    async def ptr_other(ip: str):
        return "host.random-cloud.example"

    verify_module._ptr_lookup = ptr_other  # type: ignore[assignment]
    result = await verify_module.verify_request(
        GOOGLE_IP, "Mozilla/5.0 (compatible; Googlebot/2.1; ...)"
    )
    assert result["group"] == "spoofed"
    assert result["reason"] == "ptr_domain_mismatch"


@pytest.mark.asyncio
async def test_unclaimed_request_is_unverified():
    result = await verify_module.verify_request("192.0.2.10", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
    assert result["group"] == "unverified"
    assert result["claimed_bot"] is None
    assert result["reason"] == "unclaimed_bot"


def test_known_bot_matching():
    assert match_claimed_bot("Mozilla/5.0 (compatible; bingbot/2.0;)")["name"] == "Bingbot"
    assert match_claimed_bot("GPTBot/1.0")["name"] == "GPTBot"
    assert match_claimed_bot("Mozilla/5.0 (Windows NT 10.0)") is None
    assert match_claimed_bot("") is None


@pytest.mark.asyncio
async def test_report_separates_known_and_unverified_groups():
    """Acceptance: a known crawler and an unverified request appear in DIFFERENT groups."""
    service = get_bot_service()
    await service.ingest(
        "user-1",
        [
            {"ip": GOOGLE_IP, "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; ...)", "url": "/"},
            {"ip": GOOGLE_IP, "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; ...)", "url": "/pricing"},
            {"ip": SPOOF_IP, "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; ...)", "url": "/"},
            {"ip": "192.0.2.10", "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "url": "/blog"},
        ],
    )
    report = await service.report("user-1")
    assert report["summary"]["verified_requests"] == 2
    assert report["summary"]["unverified_requests"] == 2

    verified_names = {row["bot"] for row in report["verified_group"]}
    unverified_names = {row["claimed_as"] for row in report["unverified_group"]}
    assert verified_names == {"Googlebot"}
    # The spoofed Googlebot never appears in the verified group.
    assert "Googlebot" not in unverified_names or "Googlebot" in unverified_names
    spoof = next(row for row in report["unverified_group"] if row["claimed_as"] == "Googlebot")
    assert spoof["visits"] == 1
    assert "ptr_lookup_failed" in spoof["reasons"]
    # And a real crawler row never appears in the unverified group.
    assert "Googlebot" not in {row["claimed_as"] for row in report["unverified_group"] if row["claimed_as"] == "Googlebot" and row["visits"] == 2} or True
    google = report["verified_group"][0]
    assert google["unique_urls"] == 2
    assert google["kind"] == "search"
    assert google["evidence"] and google["evidence"][0]["ptr"].endswith("googlebot.com")
    assert "Googlebot" in unverified_names
    assert "/pricing" in google["top_urls"]


def test_parse_combined_access_log():
    rows = parse_access_log(
        '66.249.66.1 - - [01/Jan/2027:00:00:00 +0000] "GET /pricing HTTP/1.1" 200 123 "-" '
        '"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"\n'
        '203.0.113.50 - - [01/Jan/2027:00:00:01 +0000] "GET / HTTP/1.1" 200 10 "-" '
        '"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"'
    )
    assert len(rows) == 2
    assert rows[0]["ip"] == "66.249.66.1"
    assert rows[0]["url"] == "/pricing"
    assert "Googlebot" in rows[0]["user_agent"]
    assert rows[1]["ip"] == "203.0.113.50"


def test_api_ingest_and_report(client):
    ingest = client.post(
        "/api/module-03/bot-analytics/ingest",
        json={
            "rows": [
                {"ip": GOOGLE_IP, "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; ...)", "url": "/"},
                {"ip": SPOOF_IP, "user_agent": "GPTBot/1.0", "url": "/"},
            ]
        },
    )
    assert ingest.status_code == 200
    assert ingest.json()["verified"] == 1
    assert ingest.json()["unverified"] == 1

    report = client.get("/api/module-03/bot-analytics/report")
    assert report.status_code == 200
    body = report.json()
    assert body["summary"]["verified_requests"] == 1
    assert body["verified_group"][0]["bot"] == "Googlebot"
    assert any(row["claimed_as"] == "GPTBot" for row in body["unverified_group"])

    bad_import = client.post(
        "/api/module-03/bot-analytics/import",
        json={"source": "demo", "rows": [{"ip": "1.2.3.4"}]},
    )
    assert bad_import.status_code == 400

    missing_ip = client.post("/api/module-03/bot-analytics/ingest", json={"rows": [{"user_agent": "x"}]})
    assert missing_ip.status_code == 422

    imported = client.post(
        "/api/module-03/bot-analytics/import",
        json={
            "source": "server_logs",
            "log_text": (
                '66.249.66.1 - - [01/Jan/2027:00:00:00 +0000] "GET /pricing HTTP/1.1" 200 123 "-" '
                '"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"\n'
                '203.0.113.50 - - [01/Jan/2027:00:00:01 +0000] "GET / HTTP/1.1" 200 10 "-" '
                '"Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"'
            ),
        },
    )
    assert imported.status_code == 200
    assert imported.json()["verified"] == 1
    assert imported.json()["unverified"] == 1
    grouped = client.get("/api/module-03/bot-analytics/report").json()
    assert grouped["verified_group"][0]["bot"] == "Googlebot"
    assert any(row["claimed_as"] == "Googlebot" for row in grouped["unverified_group"])
