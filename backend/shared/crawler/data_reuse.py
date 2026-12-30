"""Duplicate detection, content hashing, freshness, and shared page reuse."""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def content_hash(content: bytes | str) -> str:
    """SHA-256 hash used to detect page content changes."""
    if isinstance(content, str):
        payload = content.encode("utf-8", errors="replace")
    else:
        payload = content
    return hashlib.sha256(payload).hexdigest()


def detect_content_change(previous_hash: str | None, current_hash: str | None) -> bool:
    if not current_hash:
        return False
    if not previous_hash:
        return True
    return previous_hash != current_hash


def is_fresh(
    last_crawled_at: datetime | None,
    ttl_seconds: int,
    now: datetime | None = None,
) -> bool:
    if last_crawled_at is None:
        return False
    current = now or utcnow()
    if last_crawled_at.tzinfo is None:
        last_crawled_at = last_crawled_at.replace(tzinfo=timezone.utc)
    return current - last_crawled_at <= timedelta(seconds=ttl_seconds)


def should_reuse_page(page: dict[str, Any] | None, ttl_seconds: int, now: datetime | None = None) -> bool:
    """Reuse stored public page data when it is still fresh and successful."""
    if not page:
        return False
    status = page.get("http_status")
    if status is None or int(status) >= 400:
        return False
    if not page.get("content_hash"):
        return False
    crawled_at = page.get("last_successful_crawl_at") or page.get("last_crawled_at")
    return is_fresh(crawled_at, ttl_seconds, now=now)


def duplicate_url_key(normalized_url: str) -> str:
    return hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()


def recrawl_interval_hours(*, is_homepage: bool, inlink_count: int, changed_recently: bool) -> float:
    """Choose a recrawl interval from page importance and recent change."""
    if is_homepage:
        hours = 24.0
    elif inlink_count >= 20:
        hours = 48.0
    elif inlink_count >= 5:
        hours = 72.0
    else:
        hours = 168.0
    if changed_recently:
        hours = max(12.0, hours / 2)
    return hours
