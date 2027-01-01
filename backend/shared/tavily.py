"""Temporary Tavily sidecar for crawler performance experiments.

Not a production ranking, volume, or Ahrefs source. Disable with TAVILY_ENABLED=false
or by removing TAVILY_API_KEY. Easy to delete this file later.
"""
from __future__ import annotations

import os
import time
from collections import deque
from typing import Any

import httpx

TAVILY_BASE = "https://api.tavily.com"
SEARCH_TIMEOUT = 20.0
CRAWL_TIMEOUT = 90.0
_CALLS: deque[dict[str, Any]] = deque(maxlen=24)


def tavily_api_key() -> str:
    return (os.getenv("TAVILY_API_KEY") or os.getenv("TAVILY_KEY") or "").strip()


def tavily_enabled() -> bool:
    flag = (os.getenv("TAVILY_ENABLED") or "true").strip().lower()
    if flag in {"0", "false", "no", "off"}:
        return False
    return bool(tavily_api_key())


def tavily_search_depth() -> str:
    depth = (os.getenv("TAVILY_SEARCH_DEPTH") or "fast").strip().lower()
    if depth in {"basic", "advanced", "fast", "ultra-fast"}:
        return depth
    return "fast"


def tavily_crawl_limit() -> int:
    try:
        return max(1, min(int(os.getenv("TAVILY_CRAWL_LIMIT", "10")), 30))
    except (TypeError, ValueError):
        return 10


def tavily_search_limit() -> int:
    try:
        return max(1, min(int(os.getenv("TAVILY_SEARCH_MAX_RESULTS", "8")), 20))
    except (TypeError, ValueError):
        return 8


def _record(op: str, *, ms: float, ok: bool, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    row = {
        "op": op,
        "ms": round(float(ms), 1),
        "ok": bool(ok),
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        **(extra or {}),
    }
    _CALLS.appendleft(row)
    return row


def performance_snapshot() -> dict[str, Any]:
    calls = list(_CALLS)
    by_op: dict[str, list[float]] = {}
    for row in calls:
        if row.get("ok"):
            by_op.setdefault(str(row.get("op") or "other"), []).append(float(row.get("ms") or 0))
    averages = {
        op: round(sum(values) / len(values), 1) if values else None
        for op, values in by_op.items()
    }
    return {
        "enabled": tavily_enabled(),
        "configured": bool(tavily_api_key()),
        "production": False,
        "search_depth": tavily_search_depth(),
        "crawl_limit": tavily_crawl_limit(),
        "calls": calls,
        "averages_ms": averages,
        "disclaimer": (
            "Tavily is a temporary web-search/crawl helper for speed comparison. "
            "It is not Google ranking, not search volume/CPC, and not Ahrefs DR/UR."
        ),
    }


def tavily_status() -> dict[str, Any]:
    snapshot = performance_snapshot()
    snapshot["connected"] = tavily_enabled()
    snapshot["required_env"] = ["TAVILY_API_KEY"]
    if not tavily_api_key():
        snapshot["message"] = "TAVILY_API_KEY is empty. Paste the tvly- key in backend/.env."
    elif not tavily_enabled():
        snapshot["message"] = "Tavily is configured but TAVILY_ENABLED is off."
    else:
        snapshot["message"] = (
            "Tavily is on for this experiment. Domain crawls and mention search can seed "
            "extra URLs into the local crawler. Google ranks stay on SerpAPI/DataForSEO."
        )
    return snapshot


def urls_from_results(payload: dict[str, Any] | None) -> list[str]:
    rows = (payload or {}).get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    urls: list[str] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


async def _post(path: str, body: dict[str, Any], *, timeout: float, op: str) -> dict[str, Any]:
    if not tavily_enabled():
        return {
            "status": "skipped",
            "provider": "tavily",
            "results": [],
            "message": "Tavily is off. Set TAVILY_API_KEY and TAVILY_ENABLED=true for the experiment.",
        }
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{TAVILY_BASE}{path}",
                headers={
                    "Authorization": f"Bearer {tavily_api_key()}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
        elapsed_ms = (time.monotonic() - started) * 1000
        try:
            payload = response.json()
        except ValueError:
            payload = {"detail": response.text[:300]}
        if response.status_code >= 400:
            detail = payload.get("detail") if isinstance(payload, dict) else payload
            if isinstance(detail, dict):
                detail = detail.get("error") or detail
            message = str(detail or f"Tavily HTTP {response.status_code}")
            _record(op, ms=elapsed_ms, ok=False, extra={"status_code": response.status_code})
            return {
                "status": "unavailable",
                "provider": "tavily",
                "results": [],
                "http_status": response.status_code,
                "ms": round(elapsed_ms, 1),
                "message": f"{message} Results stay empty and are not invented.",
            }
        results = payload.get("results") if isinstance(payload, dict) else []
        if not isinstance(results, list):
            results = []
        remote_ms = payload.get("response_time") if isinstance(payload, dict) else None
        try:
            remote_ms = round(float(remote_ms) * 1000, 1) if remote_ms is not None else None
        except (TypeError, ValueError):
            remote_ms = None
        _record(
            op,
            ms=elapsed_ms,
            ok=True,
            extra={"result_count": len(results), "tavily_response_ms": remote_ms},
        )
        return {
            "status": "available" if results else "unavailable",
            "provider": "tavily",
            "results": results,
            "ms": round(elapsed_ms, 1),
            "tavily_response_ms": remote_ms,
            "usage": payload.get("usage") if isinstance(payload, dict) else None,
            "message": None if results else "Tavily returned no URLs. Rows stay empty and are not invented.",
        }
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = (time.monotonic() - started) * 1000
        _record(op, ms=elapsed_ms, ok=False, extra={"error": exc.__class__.__name__})
        return {
            "status": "unavailable",
            "provider": "tavily",
            "results": [],
            "ms": round(elapsed_ms, 1),
            "message": f"Tavily {op} failed ({exc.__class__.__name__}). Rows stay empty and are not invented.",
        }


async def tavily_search(
    query: str,
    *,
    max_results: int | None = None,
    exclude_domains: list[str] | None = None,
) -> dict[str, Any]:
    text = (query or "").strip()
    if not text:
        return {
            "status": "unavailable",
            "provider": "tavily",
            "query": "",
            "results": [],
            "urls": [],
            "message": "Search query is required. Results stay empty and are not invented.",
        }
    payload = await _post(
        "/search",
        {
            "query": text,
            "search_depth": tavily_search_depth(),
            "max_results": max(1, min(int(max_results or tavily_search_limit()), 20)),
            "include_answer": False,
            "include_raw_content": False,
            "include_images": False,
            "exclude_domains": [item for item in (exclude_domains or []) if item],
            "include_usage": True,
        },
        timeout=SEARCH_TIMEOUT,
        op="search",
    )
    urls = urls_from_results(payload)
    payload["query"] = text
    payload["urls"] = urls
    if payload.get("status") == "available" and not payload.get("message"):
        payload["message"] = (
            f"Tavily search returned {len(urls)} URL(s) in {payload.get('ms')} ms. "
            "This is web search, not a Google ranking."
        )
    return payload


async def tavily_crawl(
    url: str,
    *,
    limit: int | None = None,
    max_depth: int = 2,
) -> dict[str, Any]:
    start = (url or "").strip()
    if not start:
        return {
            "status": "unavailable",
            "provider": "tavily",
            "results": [],
            "urls": [],
            "message": "A start URL is required. Crawl results stay empty and are not invented.",
        }
    cap = max(1, min(int(limit or tavily_crawl_limit()), 30))
    payload = await _post(
        "/crawl",
        {
            "url": start,
            "max_depth": max(1, min(int(max_depth), 5)),
            "max_breadth": 8,
            "limit": cap,
            "allow_external": False,
            "extract_depth": "basic",
            "format": "markdown",
            "include_usage": True,
        },
        timeout=CRAWL_TIMEOUT,
        op="crawl",
    )
    urls = urls_from_results(payload)
    payload["start_url"] = start
    payload["urls"] = urls
    if payload.get("status") == "available" and not payload.get("message"):
        payload["message"] = (
            f"Tavily crawl returned {len(urls)} URL(s) in {payload.get('ms')} ms. "
            "Pages are then fetched by the local crawler for real HTML links."
        )
    return payload


def compare_timing(*, crawler_ms: float | None, tavily_ms: float | None) -> dict[str, Any]:
    crawler = round(float(crawler_ms), 1) if crawler_ms is not None else None
    tavily = round(float(tavily_ms), 1) if tavily_ms is not None else None
    faster = None
    delta_ms = None
    if crawler is not None and tavily is not None:
        delta_ms = round(crawler - tavily, 1)
        if abs(delta_ms) < 1:
            faster = "similar"
        elif delta_ms > 0:
            faster = "tavily"
        else:
            faster = "crawler"
    return {
        "crawler_ms": crawler,
        "tavily_ms": tavily,
        "delta_ms": delta_ms,
        "faster": faster,
        "production": False,
    }
