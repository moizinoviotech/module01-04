"""Canonical crawl outcome names used by both crawlers and queue accounting."""
from __future__ import annotations

FETCHED_SUCCESSFULLY = "fetched_successfully"
FAILED = "failed"
BLOCKED_BY_SSRF = "blocked_by_ssrf"
BLOCKED_BY_ROBOTS = "blocked_by_robots"
SKIPPED = "skipped"
PENDING = "pending"
RETRYING = "retrying"
ROBOTS_UNAVAILABLE = "robots_unavailable"

SUCCESS_STATUSES = {FETCHED_SUCCESSFULLY}
RETRYABLE_STATUSES = {FAILED, ROBOTS_UNAVAILABLE, RETRYING}
DISCOVERY_STATUSES = {None, "discovered", "queued", PENDING}


def is_successful_crawl(status: str | None) -> bool:
    """Return True only when a page was fetched and processed successfully."""
    return status in SUCCESS_STATUSES


def is_retryable_outcome(status: str | None) -> bool:
    return status in RETRYABLE_STATUSES


def counts_as_failure(status: str | None) -> bool:
    return bool(status) and status not in SUCCESS_STATUSES and status not in {SKIPPED, PENDING}
