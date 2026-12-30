"""Tests for content hashing, freshness, and shared page reuse."""
from datetime import datetime, timedelta, timezone

from shared.crawler.data_reuse import (
    content_hash,
    detect_content_change,
    is_fresh,
    recrawl_interval_hours,
    should_reuse_page,
)


def test_content_hash_detects_changes():
    first = content_hash("<html>one</html>")
    second = content_hash("<html>two</html>")
    assert first != second
    assert detect_content_change(first, first) is False
    assert detect_content_change(first, second) is True
    assert detect_content_change(None, first) is True


def test_fresh_pages_can_be_reused():
    now = datetime.now(timezone.utc)
    page = {
        "http_status": 200,
        "content_hash": "abc",
        "last_successful_crawl_at": now - timedelta(minutes=10),
    }
    assert is_fresh(page["last_successful_crawl_at"], 3600, now=now)
    assert should_reuse_page(page, 3600, now=now)
    stale = dict(page)
    stale["last_successful_crawl_at"] = now - timedelta(days=3)
    assert should_reuse_page(stale, 3600, now=now) is False


def test_error_pages_are_not_reused():
    page = {
        "http_status": 500,
        "content_hash": "abc",
        "last_successful_crawl_at": datetime.now(timezone.utc),
    }
    assert should_reuse_page(page, 3600) is False


def test_recrawl_interval_is_shorter_for_important_pages():
    homepage = recrawl_interval_hours(is_homepage=True, inlink_count=0, changed_recently=False)
    deep = recrawl_interval_hours(is_homepage=False, inlink_count=0, changed_recently=False)
    assert homepage < deep
