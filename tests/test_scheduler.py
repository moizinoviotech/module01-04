"""Tests for per-domain rate limiting, crawl-delay, and backoff."""
from shared.crawler.scheduler import DomainScheduler


def test_crawl_delay_and_rate_limit_choose_the_strictest_interval():
    scheduler = DomainScheduler(default_delay_seconds=1.0, urls_per_minute=30)
    assert scheduler.min_interval(None) == 2.0
    assert scheduler.min_interval(5) == 5.0


def test_error_responses_increase_backoff_multiplier():
    scheduler = DomainScheduler(default_delay_seconds=1.0, urls_per_minute=60)
    state = type("S", (), {"delay_multiplier": 1.0, "consecutive_errors": 0, "last_status": None})()
    scheduler.record_status(state, 429)
    assert state.delay_multiplier >= 2.0
    scheduler.record_status(state, 200)
    assert state.delay_multiplier < 2.0
