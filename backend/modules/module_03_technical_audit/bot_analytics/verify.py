"""Bot identity verification using DNS and official IP-range evidence.

A crawler name in a user agent is a claim, not proof. Verification combines:
1. reverse DNS plus forward confirmation against the bot's official domains,
2. membership in the publisher's cached official IP ranges when that source exists.

Classifications:
- verified: DNS and/or official IP-range evidence confirms the claim
- spoofed: reverse DNS returns a hostname outside the claimed bot's domains
- unverified: evidence is missing, incomplete, or unavailable

An IP missing from a published range is not automatically spoofed.
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from typing import Any

from modules.module_03_technical_audit.bot_analytics.bots import (
    host_matches_bot,
    match_claimed_bot,
)
from modules.module_03_technical_audit.bot_analytics.ip_ranges import (
    ensure_ip_ranges,
    match_crawler_ip,
)

DNS_TIMEOUT_SECONDS = 6.0
_ptr_cache: dict[str, str | None] = {}
_forward_cache: dict[str, list[str]] = {}


def _normalize_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


async def _ptr_lookup(ip: str) -> str | None:
    if ip in _ptr_cache:
        return _ptr_cache[ip]
    try:
        result = await asyncio.wait_for(
            asyncio.get_running_loop().run_in_executor(None, socket.gethostbyaddr, ip),
            timeout=DNS_TIMEOUT_SECONDS,
        )
    except (OSError, asyncio.TimeoutError):
        _ptr_cache[ip] = None
        return None
    hostname = str(result[0]) if result else None
    _ptr_cache[ip] = hostname
    return hostname


async def _forward_lookup(hostname: str) -> list[str]:
    if hostname in _forward_cache:
        return list(_forward_cache[hostname])
    try:
        results = await asyncio.wait_for(
            asyncio.get_running_loop().run_in_executor(None, _resolve_hostname, hostname),
            timeout=DNS_TIMEOUT_SECONDS,
        )
    except (OSError, asyncio.TimeoutError):
        _forward_cache[hostname] = []
        return []
    _forward_cache[hostname] = results
    return list(results)


def _resolve_hostname(hostname: str) -> list[str]:
    addresses: list[str] = []
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            infos = socket.getaddrinfo(hostname, None, family, socket.SOCK_STREAM)
        except OSError:
            continue
        for info in infos:
            raw = info[4][0]
            normalized = _normalize_ip(str(raw))
            if normalized and normalized not in addresses:
                addresses.append(normalized)
    return addresses


def _forward_confirms(ip: str, addresses: list[str]) -> bool:
    wanted = _normalize_ip(ip) or ip.strip()
    normalized = {_normalize_ip(item) or item for item in addresses}
    return wanted in normalized or ip.strip() in addresses


async def _dns_evidence(ip: str, claimed: dict[str, object]) -> dict[str, Any]:
    ptr = await _ptr_lookup(ip.strip())
    if not ptr:
        return {"dns_status": "ptr_lookup_failed", "ptr_hostname": None, "dns_verified": False}
    if not host_matches_bot(ptr, claimed):
        return {"dns_status": "ptr_domain_mismatch", "ptr_hostname": ptr, "dns_verified": False}
    forward = await _forward_lookup(ptr)
    if not _forward_confirms(ip, forward):
        return {"dns_status": "forward_dns_mismatch", "ptr_hostname": ptr, "dns_verified": False}
    return {"dns_status": "ptr_and_forward_confirmed", "ptr_hostname": ptr, "dns_verified": True}


async def verify_request(ip: str, user_agent: str) -> dict[str, Any]:
    """Classify one request into verified, unverified, or spoofed."""
    claimed = match_claimed_bot(user_agent)
    parsed_ip = _normalize_ip(ip) if ip else None
    base: dict[str, Any] = {
        "claimed_bot": (claimed or {}).get("name"),
        "claimed_kind": (claimed or {}).get("kind"),
        "provider": (claimed or {}).get("provider"),
        "verified_bot": None,
        "group": "unverified",
        "reason": "unclaimed_bot",
        "ptr_hostname": None,
        "dns_status": "not_checked",
        "ip_range_status": "not_checked",
        "matched_cidr": None,
        "ip_range_source": None,
        "ip_range_refreshed_at": None,
        "verification_method": None,
    }
    if not ip or not claimed:
        return base
    if not parsed_ip:
        base["reason"] = "invalid_ip"
        return base

    await ensure_ip_ranges()
    dns = await _dns_evidence(parsed_ip, claimed)
    ranges = match_crawler_ip(parsed_ip, str(claimed["name"]))
    base.update(
        {
            "ptr_hostname": dns["ptr_hostname"],
            "dns_status": dns["dns_status"],
            "ip_range_status": ranges["status"],
            "matched_cidr": ranges["matched_cidr"],
            "ip_range_source": ranges["source_url"],
            "ip_range_refreshed_at": ranges["refreshed_at"],
            "provider": claimed.get("provider") or ranges.get("provider"),
        }
    )

    if dns["dns_verified"]:
        method = "dns"
        if ranges["matched"]:
            method = "dns_and_ip_range"
        elif ranges["status"] in {"not_in_published_range", "stale_miss"}:
            method = "dns"
        base.update(
            {
                "verified_bot": claimed["name"],
                "group": "verified",
                "reason": dns["dns_status"] if method == "dns" else "dns_and_official_ip_range",
                "verification_method": method,
            }
        )
        return base

    if ranges["matched"]:
        base.update(
            {
                "verified_bot": claimed["name"],
                "group": "verified",
                "reason": "official_ip_range_match",
                "verification_method": "ip_range",
            }
        )
        return base

    if dns["dns_status"] == "ptr_domain_mismatch":
        base.update(
            {
                "group": "spoofed",
                "reason": "ptr_domain_mismatch",
                "verification_method": "dns",
            }
        )
        return base

    base["reason"] = dns["dns_status"]
    base["verification_method"] = "dns" if ranges["status"] == "unsupported" else "dns_and_ip_range"
    return base


def clear_dns_cache() -> None:
    _ptr_cache.clear()
    _forward_cache.clear()
