"""Official crawler IP-range cache for Google and OpenAI bots.

Ranges are downloaded from the publishers' JSON files, stored locally, and
refreshed daily. Incoming requests are matched against the cache with
ipaddress; the remote files are not fetched per request. Bingbot stays on
DNS verification and has no hardcoded IP list.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

FETCH_TIMEOUT_SECONDS = 10.0
REFRESH_AFTER = timedelta(hours=24)

RANGE_SOURCES: dict[str, dict[str, str]] = {
    "Googlebot": {
        "provider": "Google",
        "url": "https://developers.google.com/static/crawling/ipranges/common-crawlers.json",
    },
    "Google-Extended": {
        "provider": "Google",
        "url": "https://developers.google.com/static/crawling/ipranges/common-crawlers.json",
    },
    "GPTBot": {
        "provider": "OpenAI",
        "url": "https://openai.com/gptbot.json",
    },
    "OAI-SearchBot": {
        "provider": "OpenAI",
        "url": "https://openai.com/searchbot.json",
    },
}

_memory_ranges: list[dict[str, Any]] = []
_networks: dict[str, list[tuple[str, ipaddress._BaseNetwork]]] = {}
_refresh_lock = asyncio.Lock()
_last_ensure: datetime | None = None


def fetch_enabled() -> bool:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    flag = os.getenv("BOT_IP_RANGE_FETCH", "true").strip().lower()
    return flag not in {"0", "false", "no", "off"}


def parse_prefix_payload(payload: Any) -> list[str]:
    """Extract CIDR strings from Google/OpenAI published JSON."""
    if not isinstance(payload, dict):
        raise ValueError("IP-range payload must be a JSON object")
    prefixes = payload.get("prefixes")
    if not isinstance(prefixes, list):
        raise ValueError("IP-range payload is missing prefixes")
    cidrs: list[str] = []
    for item in prefixes:
        if not isinstance(item, dict):
            continue
        raw = item.get("ipv4Prefix") or item.get("ipv6Prefix") or item.get("cidr")
        if not raw:
            continue
        network = ipaddress.ip_network(str(raw), strict=False)
        cidrs.append(str(network))
    if not cidrs:
        raise ValueError("IP-range payload contained no CIDR prefixes")
    return cidrs


def ip_in_cidrs(ip: str, cidrs: list[str]) -> str | None:
    """Return the matching CIDR, or None. Supports IPv4 and IPv6."""
    try:
        address = ipaddress.ip_address(ip.strip())
    except ValueError:
        return None
    for cidr in cidrs:
        try:
            network = ipaddress.ip_network(cidr, strict=False)
        except ValueError:
            continue
        if address.version != network.version:
            continue
        if address in network:
            return str(network)
    return None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _download_json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "SEOPlatformBot-ip-range-cache"})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        raw = response.read()
    return json.loads(raw.decode("utf-8"))


def reset_range_cache() -> None:
    global _memory_ranges, _networks, _last_ensure
    _memory_ranges = []
    _networks = {}
    _last_ensure = None


def seed_memory_ranges(rows: list[dict[str, Any]]) -> None:
    """Test helper: load CIDR rows into the in-memory cache."""
    global _memory_ranges
    _memory_ranges = [dict(row) for row in rows]
    _rebuild_networks(_memory_ranges)


def _rebuild_networks(rows: list[dict[str, Any]]) -> None:
    grouped: dict[str, list[tuple[str, ipaddress._BaseNetwork]]] = {}
    for row in rows:
        crawler = str(row.get("crawler_name") or "")
        cidr = str(row.get("cidr") or "")
        if not crawler or not cidr:
            continue
        try:
            network = ipaddress.ip_network(cidr, strict=False)
        except ValueError:
            continue
        grouped.setdefault(crawler, []).append((str(network), network))
    _networks.clear()
    _networks.update(grouped)


def _source_rows(crawler_name: str) -> list[dict[str, Any]]:
    return [row for row in _memory_ranges if str(row.get("crawler_name")) == crawler_name]


def cache_status(crawler_name: str) -> dict[str, Any]:
    source = RANGE_SOURCES.get(crawler_name)
    rows = _source_rows(crawler_name)
    refreshed = None
    for row in rows:
        stamp = _parse_time(row.get("refreshed_at"))
        if stamp and (refreshed is None or stamp > refreshed):
            refreshed = stamp
    stale = bool(refreshed and _now() - refreshed > REFRESH_AFTER)
    return {
        "supported": source is not None,
        "provider": (source or {}).get("provider"),
        "source_url": (source or {}).get("url"),
        "available": bool(rows),
        "stale": stale,
        "refreshed_at": refreshed.isoformat() if refreshed else None,
        "prefix_count": len(rows),
    }


def match_crawler_ip(ip: str, crawler_name: str) -> dict[str, Any]:
    status = cache_status(crawler_name)
    result = {
        **status,
        "matched": False,
        "matched_cidr": None,
        "status": "unsupported" if not status["supported"] else "unavailable",
    }
    if not status["supported"]:
        return result
    if not status["available"]:
        result["status"] = "unavailable"
        return result
    try:
        address = ipaddress.ip_address(ip.strip())
    except ValueError:
        result["status"] = "invalid_ip"
        return result
    for cidr, network in _networks.get(crawler_name, []):
        if address.version != network.version:
            continue
        if address in network:
            result["matched"] = True
            result["matched_cidr"] = cidr
            result["status"] = "stale_match" if status["stale"] else "matched"
            return result
    result["status"] = "stale_miss" if status["stale"] else "not_in_published_range"
    return result


async def _load_from_repository() -> list[dict[str, Any]]:
    from modules.module_03_technical_audit.bot_analytics.repository import get_bot_repository

    repo = get_bot_repository()
    if hasattr(repo, "list_ip_ranges"):
        return await repo.list_ip_ranges()
    return list(_memory_ranges)


async def _store_ranges(rows: list[dict[str, Any]], source_url: str) -> None:
    from modules.module_03_technical_audit.bot_analytics.repository import get_bot_repository

    repo = get_bot_repository()
    if hasattr(repo, "replace_ip_ranges"):
        await repo.replace_ip_ranges(source_url, rows)


async def refresh_source(crawler_names: list[str], url: str, provider: str) -> bool:
    """Download one official JSON file and replace that source in the cache."""
    try:
        payload = await asyncio.to_thread(_download_json, url)
        cidrs = parse_prefix_payload(payload)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, OSError):
        return False
    refreshed_at = _now().isoformat()
    rows = []
    for crawler_name in crawler_names:
        for cidr in cidrs:
            rows.append(
                {
                    "provider": provider,
                    "crawler_name": crawler_name,
                    "cidr": cidr,
                    "source_url": url,
                    "refreshed_at": refreshed_at,
                }
            )
    global _memory_ranges
    _memory_ranges = [row for row in _memory_ranges if str(row.get("source_url")) != url]
    _memory_ranges.extend(rows)
    _rebuild_networks(_memory_ranges)
    await _store_ranges(rows, url)
    return True


async def ensure_ip_ranges(force: bool = False) -> dict[str, Any]:
    """Load cached ranges and refresh any source older than one day."""
    global _last_ensure, _memory_ranges
    async with _refresh_lock:
        loaded = await _load_from_repository()
        if loaded:
            _memory_ranges = loaded
            _rebuild_networks(_memory_ranges)
        elif _memory_ranges:
            _rebuild_networks(_memory_ranges)
        sources: dict[str, list[str]] = {}
        providers: dict[str, str] = {}
        for crawler_name, meta in RANGE_SOURCES.items():
            sources.setdefault(meta["url"], []).append(crawler_name)
            providers[meta["url"]] = meta["provider"]
        refreshed = []
        failed = []
        if fetch_enabled():
            for url, crawler_names in sources.items():
                status = cache_status(crawler_names[0])
                needs_refresh = force or (not status["available"]) or status["stale"]
                if not needs_refresh:
                    continue
                ok = await refresh_source(crawler_names, url, providers[url])
                if ok:
                    refreshed.append(url)
                else:
                    failed.append(url)
        _last_ensure = _now()
        return {
            "refreshed": refreshed,
            "failed": failed,
            "sources": [cache_status(name) | {"crawler_name": name} for name in RANGE_SOURCES],
        }


def range_report() -> list[dict[str, Any]]:
    rows = []
    for name, meta in RANGE_SOURCES.items():
        status = cache_status(name)
        rows.append(
            {
                "provider": meta["provider"],
                "crawler_name": name,
                "source_url": meta["url"],
                "refreshed_at": status["refreshed_at"],
                "stale": status["stale"],
                "available": status["available"],
                "prefix_count": status["prefix_count"],
            }
        )
    return rows
