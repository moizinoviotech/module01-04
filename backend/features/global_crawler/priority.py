"""Measurable URL priority scoring for the global crawler.

Score (higher is crawled sooner):

    score = 100 * is_seed
          + 40 * is_homepage
          + 30 / (1 + depth)
          + 15 * log2(1 + inlink_count)
          + 25 * min(staleness_ratio, 2)
          - 10 * error_count

staleness_ratio is hours_since_last_crawl / recrawl_interval_hours.
URLs that have never been crawled use a staleness_ratio of 2.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from shared.crawler.data_reuse import recrawl_interval_hours
from shared.crawler.url_normalizer import is_homepage


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def compute_priority(
    *,
    url: str,
    depth: int = 0,
    inlink_count: int = 0,
    is_seed: bool = False,
    last_crawled_at: datetime | None = None,
    error_count: int = 0,
    now: datetime | None = None,
    changed_recently: bool = False,
) -> float:
    """Return a numeric priority used to order the global crawl queue."""
    homepage = is_homepage(url)
    interval = recrawl_interval_hours(
        is_homepage=homepage,
        inlink_count=inlink_count,
        changed_recently=changed_recently,
    )
    current = now or datetime.now(timezone.utc)
    crawled = _aware(last_crawled_at)
    if crawled is None:
        staleness_ratio = 2.0
    else:
        hours = max(0.0, (current - crawled).total_seconds() / 3600)
        staleness_ratio = hours / interval if interval else 2.0
    score = 0.0
    score += 100.0 if is_seed else 0.0
    score += 40.0 if homepage else 0.0
    score += 30.0 / (1 + max(depth, 0))
    score += 15.0 * math.log2(1 + max(inlink_count, 0))
    score += 25.0 * min(staleness_ratio, 2.0)
    score -= 10.0 * max(error_count, 0)
    return round(score, 4)


def priority_for_record(record: dict[str, Any], *, is_seed: bool = False) -> float:
    return compute_priority(
        url=record.get("normalized_url") or record.get("url") or "",
        depth=int(record.get("depth") or 0),
        inlink_count=int(record.get("inlink_count") or 0),
        is_seed=is_seed or bool(record.get("is_seed")),
        last_crawled_at=record.get("last_crawled_at"),
        error_count=int(record.get("error_count") or 0),
        changed_recently=bool(record.get("changed_recently")),
    )
