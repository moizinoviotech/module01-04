"""AH-M08 IndexNow submission client.

IndexNow notifies participating search engines (Bing, Yandex, Seznam and others) about
added, updated, or removed URLs. It does not guarantee indexing — submission responses
are recorded separately from any later observed indexing status.
"""
from __future__ import annotations

from typing import Any

import httpx

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
INDEXNOW_HOST = "api.indexnow.org"
MAX_URLS_PER_SUBMISSION = 10_000


class IndexNowError(RuntimeError):
    """Raised when an IndexNow submission fails."""


def key_file_url(host: str, key: str) -> str:
    return f"https://{host}/{key}.txt"


def build_payload(host: str, key: str, urls: list[str], key_location: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"host": host, "key": key, "urlList": urls}
    if key_location:
        payload["keyLocation"] = key_location
    return payload


async def check_key_file(host: str, key: str) -> dict[str, Any]:
    """Fetch the hosted key file. Absence is a warning, not a blocker — the user may
    host it on a different stack or check later."""
    url = key_file_url(host, key)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url)
        body = response.text.strip()[:200]
        return {
            "url": url,
            "checked": True,
            "reachable": response.status_code == 200,
            "http_status": response.status_code,
            "body_matches_key": body == key,
        }
    except Exception as exc:
        return {"url": url, "checked": True, "reachable": False, "http_status": None, "error": str(exc)[:200]}


async def submit_urls(
    host: str,
    key: str,
    urls: list[str],
    action: str,
    key_location: str | None = None,
    engine: str = INDEXNOW_HOST,
) -> dict[str, Any]:
    """Send an IndexNow notification and return the recorded response."""
    clean_urls = [str(item).strip() for item in urls if str(item).strip()]
    if not clean_urls:
        raise IndexNowError("At least one URL is required")
    if len(clean_urls) > MAX_URLS_PER_SUBMISSION:
        raise IndexNowError(f"IndexNow accepts at most {MAX_URLS_PER_SUBMISSION} URLs per submission")
    if action not in {"added", "updated", "deleted"}:
        raise IndexNowError("action must be added, updated, or deleted")
    endpoint = f"https://{engine}/indexnow"
    payload = build_payload(host, key, clean_urls, key_location)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(endpoint, json=payload)
        body = response.text.strip()[:500]
        return {
            "engine": engine,
            "endpoint": endpoint,
            "http_status": response.status_code,
            "accepted": response.status_code in {200, 202},
            "response_body": body,
            "submitted_urls": len(clean_urls),
        }
    except Exception as exc:
        return {
            "engine": engine,
            "endpoint": endpoint,
            "http_status": None,
            "accepted": False,
            "response_body": f"request_failed: {str(exc)[:200]}",
            "submitted_urls": len(clean_urls),
        }
