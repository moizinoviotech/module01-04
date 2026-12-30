"""Reusable static-asset cache, separate from HTML page snapshots."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

ASSET_CONTENT_TYPES = (
    "text/css",
    "text/javascript",
    "application/javascript",
    "application/x-javascript",
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/gif",
    "image/webp",
    "image/svg+xml",
    "image/x-icon",
    "image/vnd.microsoft.icon",
    "font/woff",
    "font/woff2",
    "application/font-woff",
    "application/font-woff2",
)
EXECUTABLE_HINTS = (
    "application/x-msdownload",
    "application/x-executable",
    "application/x-dosexec",
    "application/octet-stream",
)


def is_asset_content_type(content_type: str) -> bool:
    lowered = (content_type or "").split(";")[0].strip().lower()
    if not lowered or lowered in EXECUTABLE_HINTS:
        return False
    return lowered in ASSET_CONTENT_TYPES or lowered.startswith("image/") or lowered.startswith("font/")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cache_control_max_age(header: str | None) -> int | None:
    if not header:
        return None
    for part in header.split(","):
        item = part.strip().lower()
        if item.startswith("max-age="):
            try:
                return max(0, int(item.split("=", 1)[1]))
            except ValueError:
                return None
        if item in {"no-store", "no-cache"}:
            return 0
    return None


class AssetCache:
    """In-memory asset cache with Cache-Control, ETag, and Last-Modified."""

    def __init__(self, default_ttl_seconds: int = 3600, max_entries: int = 2000) -> None:
        self.default_ttl_seconds = default_ttl_seconds
        self.max_entries = max_entries
        self._entries: dict[str, dict[str, Any]] = {}

    def get(self, url: str) -> dict[str, Any] | None:
        return self._entries.get(url)

    def get_fresh(self, url: str) -> dict[str, Any] | None:
        entry = self._entries.get(url)
        if not entry:
            return None
        expires_at = entry.get("expires_at")
        fresh = bool(expires_at and expires_at > _utcnow())
        payload = dict(entry)
        payload["fresh"] = fresh
        return payload if fresh else payload

    def conditional_headers(self, url: str) -> dict[str, str]:
        entry = self._entries.get(url)
        if not entry:
            return {}
        headers: dict[str, str] = {}
        if entry.get("etag"):
            headers["If-None-Match"] = str(entry["etag"])
        if entry.get("last_modified"):
            headers["If-Modified-Since"] = str(entry["last_modified"])
        return headers

    def store_fetch(self, url: str, result: Any) -> dict[str, Any]:
        headers = {key.lower(): value for key, value in (result.headers or {}).items()}
        max_age = cache_control_max_age(headers.get("cache-control"))
        ttl = self.default_ttl_seconds if max_age is None else max_age
        record = {
            "url": url,
            "status_code": result.status_code,
            "headers": headers,
            "content": result.content,
            "content_type": result.content_type,
            "etag": headers.get("etag"),
            "last_modified": headers.get("last-modified"),
            "cache_control": headers.get("cache-control"),
            "fetched_at": _utcnow(),
            "expires_at": _utcnow() + timedelta(seconds=ttl),
            "size_bytes": len(result.content or b""),
        }
        if len(self._entries) >= self.max_entries and url not in self._entries:
            oldest = min(self._entries.values(), key=lambda item: item["fetched_at"])
            self._entries.pop(oldest["url"], None)
        self._entries[url] = record
        return record

    def stats(self) -> dict[str, int]:
        return {"entries": len(self._entries)}


def parse_http_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed
