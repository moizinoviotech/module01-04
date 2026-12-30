"""Per-domain request scheduling, crawl-delay, and adaptive backoff."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class DomainState:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    next_allowed_at: float = 0.0
    delay_multiplier: float = 1.0
    consecutive_errors: int = 0
    last_status: int | None = None


class DomainScheduler:
    """Serialize requests per domain and honor crawl-delay plus backoff.

    Effective delay is:
        max(default_delay, robots_crawl_delay, 60 / urls_per_minute) * multiplier

    The multiplier grows after 429, 4xx, and 5xx responses and slowly recovers
    after successful responses.
    """

    def __init__(
        self,
        *,
        default_delay_seconds: float = 1.0,
        urls_per_minute: float | None = None,
        max_multiplier: float = 32.0,
    ) -> None:
        self.default_delay_seconds = default_delay_seconds
        self.urls_per_minute = urls_per_minute
        self.max_multiplier = max_multiplier
        self._domains: dict[str, DomainState] = {}
        self._states_lock = asyncio.Lock()

    async def _state(self, domain: str) -> DomainState:
        async with self._states_lock:
            if domain not in self._domains:
                self._domains[domain] = DomainState()
            return self._domains[domain]

    def min_interval(self, crawl_delay: float | None) -> float:
        rate_interval = 0.0
        if self.urls_per_minute and self.urls_per_minute > 0:
            rate_interval = 60.0 / self.urls_per_minute
        robots_delay = crawl_delay or 0.0
        return max(self.default_delay_seconds, robots_delay, rate_interval)

    async def acquire(self, domain: str, crawl_delay: float | None = None) -> None:
        state = await self._state(domain)
        await state.lock.acquire()
        now = time.monotonic()
        wait_for = state.next_allowed_at - now
        if wait_for > 0:
            await asyncio.sleep(wait_for)

    async def release(
        self,
        domain: str,
        *,
        crawl_delay: float | None = None,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        state = await self._state(domain)
        self.record_status(state, status_code)
        interval = self.min_interval(crawl_delay) * state.delay_multiplier
        if retry_after:
            interval = max(interval, retry_after)
        state.next_allowed_at = time.monotonic() + interval
        if state.lock.locked():
            state.lock.release()

    def record_status(self, state: DomainState, status_code: int | None) -> None:
        state.last_status = status_code
        if status_code is None:
            state.consecutive_errors += 1
            state.delay_multiplier = min(self.max_multiplier, state.delay_multiplier * 1.5)
            return
        if status_code == 429:
            state.consecutive_errors += 1
            state.delay_multiplier = min(self.max_multiplier, max(2.0, state.delay_multiplier * 2))
            return
        if status_code >= 500:
            state.consecutive_errors += 1
            state.delay_multiplier = min(self.max_multiplier, state.delay_multiplier * 1.5)
            return
        if status_code >= 400:
            state.consecutive_errors += 1
            state.delay_multiplier = min(self.max_multiplier, state.delay_multiplier * 1.2)
            return
        state.consecutive_errors = 0
        state.delay_multiplier = max(1.0, state.delay_multiplier * 0.9)

    def snapshot(self) -> dict[str, dict[str, float | int | None]]:
        return {
            domain: {
                "delay_multiplier": state.delay_multiplier,
                "consecutive_errors": state.consecutive_errors,
                "last_status": state.last_status,
            }
            for domain, state in self._domains.items()
        }
