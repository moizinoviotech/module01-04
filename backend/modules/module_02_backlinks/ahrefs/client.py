"""Ahrefs Site Explorer API v3 client. Licensed metrics only. Never invents DR/UR."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

AHREFS_BASE = "https://api.ahrefs.com/v3"
AHREFS_DOMAIN_RATING_FREE_URL = f"{AHREFS_BASE}/public/domain-rating-free"
AHREFS_DOMAIN_RATING_URL = f"{AHREFS_BASE}/site-explorer/domain-rating"
AHREFS_URL_RATING_URL = f"{AHREFS_BASE}/site-explorer/url-rating"
AHREFS_BACKLINKS_STATS_URL = f"{AHREFS_BASE}/site-explorer/backlinks-stats"
AHREFS_BACKLINKS_URL = f"{AHREFS_BASE}/site-explorer/all-backlinks"
AHREFS_REFDOMAINS_URL = f"{AHREFS_BASE}/site-explorer/refdomains"
AHREFS_CONTENT_SEARCH_URL = f"{AHREFS_BASE}/content-explorer/search"
BACKLINK_SELECT = "url_from,url_to,anchor,nofollow,domain_rating_source,first_seen,last_seen"
CONTENT_SELECT = "url,title"
REFDOMAIN_SELECT = "domain,domain_rating,backlinks,first_seen,last_seen"
DEFAULT_LIMIT = 20
MAX_LIMIT = 50
CACHE_TTL_SECONDS = 6 * 60 * 60

_CACHE: dict[str, tuple[float, Any]] = {}
_SITE_EXPLORER_DENIED_UNTIL = 0.0


class AhrefsApiError(RuntimeError):
    """Raised when Ahrefs is configured but the live request fails."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _load_ahrefs_env() -> None:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def _env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    _load_ahrefs_env()
    return (os.getenv(name) or "").strip()


def ahrefs_api_key() -> str:
    raw = _env("AHREFS_API_KEY") or _env("AHREFS_TOKEN") or _env("HREFS_API_KEY")
    token = raw.strip().strip('"').strip("'").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return token


def ahrefs_configured() -> bool:
    return bool(ahrefs_api_key())


def ahrefs_missing_fields() -> list[str]:
    return [] if ahrefs_configured() else ["AHREFS_API_KEY"]


def reset_ahrefs_cache() -> None:
    global _SITE_EXPLORER_DENIED_UNTIL
    _CACHE.clear()
    _SITE_EXPLORER_DENIED_UNTIL = 0.0


def site_explorer_denied() -> bool:
    return time.monotonic() < _SITE_EXPLORER_DENIED_UNTIL


def mark_site_explorer_denied() -> None:
    global _SITE_EXPLORER_DENIED_UNTIL
    _SITE_EXPLORER_DENIED_UNTIL = time.monotonic() + CACHE_TTL_SECONDS


def ahrefs_report_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _cache_get(key: str) -> Any | None:
    hit = _CACHE.get(key)
    if not hit:
        return None
    stamp, value = hit
    if time.monotonic() - stamp > CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.monotonic(), value)


def _limit(value: int | None) -> int:
    try:
        return max(1, min(int(value or DEFAULT_LIMIT), MAX_LIMIT))
    except (TypeError, ValueError):
        return DEFAULT_LIMIT


def _error_message(payload: Any, fallback: str) -> str:
    if isinstance(payload, dict):
        for key in ("error", "message", "error_description"):
            text = payload.get(key)
            if text:
                return str(text)
    if isinstance(payload, list) and payload:
        return " ".join(str(item) for item in payload if item)
    if isinstance(payload, str) and payload.strip():
        return payload.strip()
    return fallback


def _unauthorized_message(path_url: str) -> str:
    if "/public/" in path_url:
        return (
            "Ahrefs rejected this API key (401). Check AHREFS_API_KEY in backend/.env. "
            "Domain Rating stays empty and is not invented."
        )
    return (
        "Ahrefs rejected this key for Site Explorer (401 Unauthorized). "
        "A public API key can fetch Domain Rating only. Mentions, URL Rating, and backlinks "
        "need a paid Ahrefs key (Content Explorer / Site Explorer) from Account settings → API keys. "
        "Values stay empty."
    )


async def ahrefs_get(path_url: str, params: dict[str, Any]) -> dict[str, Any]:
    key = ahrefs_api_key()
    if not key:
        raise AhrefsApiError("Ahrefs API key is missing. Add AHREFS_API_KEY in backend/.env.")
    if "/public/" not in path_url and site_explorer_denied():
        raise AhrefsApiError(_unauthorized_message(path_url), status_code=401)
    cache_key = f"{path_url}|{sorted(params.items())}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    query = {name: value for name, value in params.items() if value is not None and value != ""}
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.get(
            path_url,
            params=query,
            headers={
                "Authorization": f"Bearer {key}",
                "Accept": "application/json",
            },
        )
    try:
        payload = response.json() if response.content else {}
    except ValueError as exc:
        raise AhrefsApiError(f"Ahrefs returned a non-JSON response ({response.status_code})") from exc
    if response.status_code == 401:
        if "/public/" not in path_url:
            mark_site_explorer_denied()
        raise AhrefsApiError(_unauthorized_message(path_url), status_code=401)
    if response.status_code >= 400:
        raise AhrefsApiError(
            _error_message(payload, f"Ahrefs request failed ({response.status_code})"),
            status_code=response.status_code,
        )
    if not isinstance(payload, dict):
        raise AhrefsApiError("Ahrefs returned an unexpected payload")
    _cache_set(cache_key, payload)
    return payload


def parse_domain_rating(payload: dict[str, Any]) -> dict[str, Any]:
    block = payload.get("domain_rating")
    if not isinstance(block, dict):
        block = payload
    score = block.get("domain_rating")
    try:
        score = float(score) if score is not None else None
    except (TypeError, ValueError):
        score = None
    rank = block.get("ahrefs_rank")
    try:
        rank = int(rank) if rank is not None else None
    except (TypeError, ValueError):
        rank = None
    license_url = block.get("license")
    return {
        "domain_rating": score,
        "ahrefs_rank": rank,
        "license": str(license_url) if license_url else None,
    }


def parse_url_rating(payload: dict[str, Any]) -> dict[str, Any]:
    block = payload.get("url_rating")
    if not isinstance(block, dict):
        block = payload
    score = block.get("url_rating")
    try:
        score = float(score) if score is not None else None
    except (TypeError, ValueError):
        score = None
    rank = block.get("ahrefs_rank")
    try:
        rank = int(rank) if rank is not None else None
    except (TypeError, ValueError):
        rank = None
    return {"url_rating": score, "ahrefs_rank": rank}


def parse_backlinks_stats(payload: dict[str, Any]) -> dict[str, Any]:
    metrics = payload.get("metrics") if isinstance(payload.get("metrics"), dict) else payload
    return {
        "live": metrics.get("live"),
        "live_refdomains": metrics.get("live_refdomains"),
        "all_time": metrics.get("all_time"),
        "all_time_refdomains": metrics.get("all_time_refdomains"),
    }


def parse_backlinks(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in payload.get("backlinks") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("url_from") or "").strip()
        target = str(item.get("url_to") or "").strip()
        if not source or not target:
            continue
        rows.append(
            {
                "source_url": source,
                "target_url": target,
                "anchor_text": item.get("anchor"),
                "nofollow": bool(item.get("nofollow")),
                "domain_rating_source": item.get("domain_rating_source"),
                "first_seen": item.get("first_seen"),
                "last_seen": item.get("last_seen"),
                "source": "ahrefs_api",
            }
        )
    return rows


def parse_refdomains(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in payload.get("refdomains") or []:
        if not isinstance(item, dict):
            continue
        domain = str(item.get("domain") or "").strip()
        if not domain:
            continue
        rows.append(
            {
                "referring_domain": domain,
                "domain_rating": item.get("domain_rating"),
                "backlinks": item.get("backlinks"),
                "first_seen": item.get("first_seen"),
                "last_seen": item.get("last_seen"),
                "source": "ahrefs_api",
            }
        )
    return rows


def parse_content_pages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    block = None
    for key in ("articles", "pages", "content", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            block = value
            break
    rows: list[dict[str, Any]] = []
    for item in block or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("page_url") or "").strip()
        if not url:
            continue
        rows.append(
            {
                "url": url,
                "title": item.get("title") or item.get("page_title"),
                "source": "ahrefs_api",
            }
        )
    return rows
