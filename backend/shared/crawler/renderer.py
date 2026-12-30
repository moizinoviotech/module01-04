"""Optional Playwright renderer shared by both crawlers.

HTTPX remains the default fetch path. Playwright is used only when rendering is
explicitly enabled or when the fetched HTML looks like an empty JavaScript shell.
A single browser instance is reused. Every navigation and subresource request is
checked with the same SSRF rules as HTTP fetching.
"""
from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

from config import settings
from shared.crawler.models import FetchResult
from shared.crawler.safety import Resolver, TargetBlockedError, validate_public_target

SAFE_NON_NETWORK_SCHEMES = {"data", "blob", "about"}


def html_needs_render(html: str) -> bool:
    """Return True when static HTML looks like a JavaScript shell."""
    lowered = (html or "").lower()
    if "<script" not in lowered:
        return False
    text = lowered
    for token in ("<script", "</script>", "<style", "</style>"):
        text = text.replace(token, " ")
    visible = "".join(ch for ch in text if ch.isalnum())
    return len(visible) < 80


class PageRenderer:
    """Reuse one Chromium browser and bound concurrent pages."""

    def __init__(
        self,
        *,
        resolver: Resolver | None = None,
        timeout_ms: int | None = None,
        wait_until: str | None = None,
        max_concurrency: int | None = None,
    ) -> None:
        self.resolver = resolver
        self.timeout_ms = timeout_ms or settings.RENDER_TIMEOUT_MS
        self.wait_until = wait_until or settings.RENDER_WAIT_UNTIL
        self.max_concurrency = max_concurrency or settings.RENDER_MAX_CONCURRENCY
        self._playwright = None
        self._browser = None
        self._lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(self.max_concurrency)
        self.available = True
        self.last_error: str | None = None

    async def start(self) -> None:
        async with self._lock:
            if self._browser is not None:
                return
            try:
                from playwright.async_api import async_playwright
            except ImportError as exc:
                self.available = False
                self.last_error = "Playwright is not installed"
                raise RuntimeError(self.last_error) from exc
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage"],
            )

    async def aclose(self) -> None:
        async with self._lock:
            if self._browser is not None:
                await self._browser.close()
                self._browser = None
            if self._playwright is not None:
                await self._playwright.stop()
                self._playwright = None

    async def render(self, url: str, *, user_agent: str) -> FetchResult:
        try:
            validate_public_target(url, resolver=self.resolver)
        except TargetBlockedError as exc:
            return FetchResult(
                requested_url=url,
                final_url=url,
                status_code=None,
                error=str(exc),
                blocked_reason="ssrf_blocked",
            )
        await self.start()
        assert self._browser is not None
        async with self._semaphore:
            context = await self._browser.new_context(
                user_agent=user_agent,
                ignore_https_errors=False,
                java_script_enabled=True,
                bypass_csp=False,
            )
            page = await context.new_page()
            blocked: list[str] = []

            async def _guard(route: Any) -> None:
                request_url = route.request.url
                scheme = urlparse(request_url).scheme
                if scheme in SAFE_NON_NETWORK_SCHEMES:
                    await route.continue_()
                    return
                try:
                    validate_public_target(request_url, resolver=self.resolver)
                except TargetBlockedError:
                    blocked.append(request_url)
                    await route.abort()
                    return
                await route.continue_()

            await page.route("**/*", _guard)
            try:
                response = await page.goto(
                    url,
                    wait_until=self.wait_until,
                    timeout=self.timeout_ms,
                )
                final_url = page.url
                validate_public_target(final_url, resolver=self.resolver)
                html = await page.content()
                status = response.status if response is not None else None
                headers = dict(response.headers) if response is not None else {}
                return FetchResult(
                    requested_url=url,
                    final_url=final_url,
                    status_code=status,
                    headers={key.lower(): value for key, value in headers.items()},
                    content=html.encode("utf-8"),
                    content_type=headers.get("content-type", "text/html"),
                    error="blocked_subresource" if blocked and not html else None,
                )
            except TargetBlockedError as exc:
                return FetchResult(
                    requested_url=url,
                    final_url=url,
                    status_code=None,
                    error=str(exc),
                    blocked_reason="ssrf_blocked",
                )
            except Exception as exc:
                self.last_error = str(exc)
                return FetchResult(
                    requested_url=url,
                    final_url=url,
                    status_code=None,
                    error=f"render_failed: {exc}",
                )
            finally:
                await page.close()
                await context.close()


class FakeRenderer:
    """Deterministic renderer for tests that should not launch Chromium."""

    def __init__(self, pages: dict[str, str], resolver: Resolver | None = None) -> None:
        self.pages = pages
        self.resolver = resolver
        self.calls: list[str] = []

    async def aclose(self) -> None:
        return None

    async def render(self, url: str, *, user_agent: str) -> FetchResult:
        del user_agent
        self.calls.append(url)
        try:
            validate_public_target(url, resolver=self.resolver)
        except TargetBlockedError as exc:
            return FetchResult(
                requested_url=url,
                final_url=url,
                status_code=None,
                error=str(exc),
                blocked_reason="ssrf_blocked",
            )
        html = self.pages.get(url, "")
        return FetchResult(
            requested_url=url,
            final_url=url,
            status_code=200,
            headers={"content-type": "text/html"},
            content=html.encode("utf-8"),
            content_type="text/html",
        )
