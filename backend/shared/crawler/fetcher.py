"""HTTP fetching with redirects, retries, timeouts, and size limits."""
from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from config import settings
from shared.crawler.assets import ASSET_CONTENT_TYPES, AssetCache, is_asset_content_type
from shared.crawler.models import FetchResult
from shared.crawler.pinned_transport import build_pinned_transport
from shared.crawler.safety import Resolver, TargetBlockedError, validate_public_target
from shared.crawler.url_normalizer import normalize_url

PAGE_CONTENT_TYPES = (
    "text/html",
    "application/xhtml+xml",
)
ROBOTS_CONTENT_TYPES = (
    "text/plain",
    "text/html",
    "application/octet-stream",
)
SITEMAP_CONTENT_TYPES = (
    "application/xml",
    "text/xml",
    "application/xhtml+xml",
    "text/plain",
    "application/gzip",
    "application/x-gzip",
    "application/octet-stream",
)
RETRY_STATUSES = {429, 500, 502, 503, 504}
BLOCKED_CONTENT_HINTS = (
    "application/zip",
    "application/x-msdownload",
    "application/x-executable",
    "application/x-dosexec",
    "application/octet-stream",
    "application/pdf",
    "audio/",
    "video/",
)
ASSET_MAX_BYTES = 2_000_000


class SafeTransport(httpx.AsyncBaseTransport):
    """Validate DNS/IP targets before and after each request to reduce SSRF risk."""

    def __init__(self, inner: httpx.AsyncBaseTransport, resolver: Resolver | None = None) -> None:
        self.inner = inner
        self.resolver = resolver

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        validate_public_target(str(request.url), resolver=self.resolver)
        response = await self.inner.handle_async_request(request)
        validate_public_target(str(request.url), resolver=self.resolver)
        return response


def _header_map(headers: httpx.Headers) -> dict[str, str]:
    return {key.lower(): value for key, value in headers.items()}


def _content_type_allowed(purpose: str, content_type: str) -> bool:
    lowered = (content_type or "").split(";")[0].strip().lower()
    if purpose == "robots":
        return not lowered or lowered in ROBOTS_CONTENT_TYPES or lowered.startswith("text/")
    if purpose == "sitemap":
        return (
            not lowered
            or lowered in SITEMAP_CONTENT_TYPES
            or lowered.endswith("+xml")
            or lowered.startswith("text/")
        )
    if purpose == "asset":
        return is_asset_content_type(lowered)
    if not lowered:
        return True
    if any(lowered.startswith(hint) or lowered == hint for hint in BLOCKED_CONTENT_HINTS):
        return False
    return any(lowered == allowed or lowered.startswith(allowed) for allowed in PAGE_CONTENT_TYPES)


def _retry_after_seconds(headers: dict[str, str]) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


class HttpFetcher:
    """Shared fetcher used by the global crawler and Site Audit crawler."""

    def __init__(
        self,
        *,
        user_agent: str,
        resolver: Resolver | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        connect_timeout: float | None = None,
        read_timeout: float | None = None,
        max_bytes: int | None = None,
        max_redirects: int | None = None,
        max_retries: int = 3,
        retry_backoff_seconds: float = 0.5,
        skip_safety_checks: bool = False,
        asset_cache: AssetCache | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.resolver = resolver
        self.max_bytes = max_bytes if max_bytes is not None else settings.FETCH_MAX_BYTES
        self.max_redirects = max_redirects if max_redirects is not None else settings.FETCH_MAX_REDIRECTS
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.skip_safety_checks = skip_safety_checks
        self.asset_cache = asset_cache or AssetCache()
        self.pinned_backend = None
        timeout = httpx.Timeout(
            connect=connect_timeout if connect_timeout is not None else settings.FETCH_CONNECT_TIMEOUT,
            read=read_timeout if read_timeout is not None else settings.FETCH_READ_TIMEOUT,
            write=read_timeout if read_timeout is not None else settings.FETCH_READ_TIMEOUT,
            pool=connect_timeout if connect_timeout is not None else settings.FETCH_CONNECT_TIMEOUT,
        )
        if transport is None:
            inner, self.pinned_backend = build_pinned_transport(resolver)
        else:
            inner = transport
        safe_transport: httpx.AsyncBaseTransport
        if skip_safety_checks:
            safe_transport = inner
        else:
            safe_transport = SafeTransport(inner, resolver=resolver)
        self._cache: dict[str, FetchResult] = {}
        self._client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            transport=safe_transport,
            trust_env=False,
            headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml,application/xml,text/plain;q=0.9,*/*;q=0.1"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch(
        self,
        url: str,
        *,
        purpose: str = "page",
        check_robots: bool = True,
    ) -> FetchResult:
        del check_robots  # robots checks happen in the crawl manager
        cache_key = f"{purpose}:{normalize_url(url) or url}"
        if purpose in {"robots", "sitemap"} and cache_key in self._cache:
            return self._cache[cache_key]
        if purpose == "asset":
            cached = self.asset_cache.get_fresh(normalize_url(url) or url)
            if cached and cached.get("fresh"):
                return FetchResult(
                    requested_url=url,
                    final_url=url,
                    status_code=int(cached.get("status_code") or 200),
                    headers=cached.get("headers") or {},
                    content=cached.get("content") or b"",
                    content_type=cached.get("content_type") or "",
                )
        started = time.perf_counter()
        normalized = normalize_url(url)
        if not normalized:
            return FetchResult(
                requested_url=url,
                final_url=url,
                status_code=None,
                error="invalid_url",
                blocked_reason="invalid_url",
            )
        try:
            result = await self._fetch_with_redirects(normalized, purpose=purpose)
        except TargetBlockedError as exc:
            result = FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=None,
                error=str(exc),
                blocked_reason="ssrf_blocked",
            )
        except httpx.TimeoutException:
            result = FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=None,
                error="timeout",
            )
        except httpx.HTTPError as exc:
            result = FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=None,
                error=str(exc),
            )
        result.elapsed_ms = int((time.perf_counter() - started) * 1000)
        if purpose in {"robots", "sitemap"} and result.ok:
            self._cache[cache_key] = result
        if purpose == "asset" and result.ok and result.status_code == 200:
            self.asset_cache.store_fetch(normalize_url(url) or url, result)
        return result

    async def _fetch_with_redirects(self, url: str, *, purpose: str) -> FetchResult:
        current = url
        chain: list[dict[str, Any]] = []
        seen: set[str] = set()
        for _ in range(self.max_redirects + 1):
            if current in seen:
                return FetchResult(
                    requested_url=url,
                    final_url=current,
                    status_code=None,
                    redirect_chain=chain,
                    error="redirect_loop",
                    blocked_reason="redirect_loop",
                )
            seen.add(current)
            if not self.skip_safety_checks:
                validate_public_target(current, resolver=self.resolver)
            extra_headers = None
            if purpose == "asset":
                extra_headers = self.asset_cache.conditional_headers(current)
            response, body, truncated = await self._request_with_retries(current, extra_headers)
            if purpose == "asset" and response.status_code == 304:
                cached = self.asset_cache.get(current)
                if cached:
                    return FetchResult(
                        requested_url=url,
                        final_url=current,
                        status_code=200,
                        headers=cached.get("headers") or {},
                        content=cached.get("content") or b"",
                        content_type=cached.get("content_type") or "",
                        redirect_chain=chain,
                    )
            headers = _header_map(response.headers)
            content_type = headers.get("content-type", "")
            status = response.status_code
            if status in {301, 302, 303, 307, 308}:
                location = headers.get("location")
                chain.append({"url": current, "status_code": status, "location": location})
                if not location:
                    return FetchResult(
                        requested_url=url,
                        final_url=current,
                        status_code=status,
                        headers=headers,
                        content=body,
                        content_type=content_type,
                        redirect_chain=chain,
                        error="redirect_missing_location",
                    )
                next_url = normalize_url(urljoin(current, location))
                if not next_url:
                    return FetchResult(
                        requested_url=url,
                        final_url=current,
                        status_code=status,
                        headers=headers,
                        redirect_chain=chain,
                        error="invalid_redirect",
                        blocked_reason="invalid_redirect",
                    )
                if not self.skip_safety_checks:
                    validate_public_target(next_url, resolver=self.resolver)
                current = next_url
                continue
            if not _content_type_allowed(purpose, content_type):
                return FetchResult(
                    requested_url=url,
                    final_url=current,
                    status_code=status,
                    headers=headers,
                    content=b"",
                    content_type=content_type,
                    redirect_chain=chain,
                    error="unsupported_content_type",
                    blocked_reason="unsupported_content_type",
                )
            return FetchResult(
                requested_url=url,
                final_url=current,
                status_code=status,
                headers=headers,
                content=body,
                content_type=content_type,
                redirect_chain=chain,
                truncated=truncated,
                error="response_too_large" if truncated else None,
            )
        return FetchResult(
            requested_url=url,
            final_url=current,
            status_code=None,
            redirect_chain=chain,
            error="too_many_redirects",
            blocked_reason="too_many_redirects",
        )

    async def _request_with_retries(
        self, url: str, extra_headers: dict[str, str] | None = None
    ) -> tuple[httpx.Response, bytes, bool]:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response, body, truncated = await self._stream_once(url, extra_headers)
                if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                    delay = self.retry_backoff_seconds * (2**attempt)
                    retry_after = _retry_after_seconds(_header_map(response.headers))
                    if retry_after is not None:
                        delay = max(delay, retry_after)
                    if delay:
                        await asyncio.sleep(delay)
                    continue
                return response, body, truncated
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    raise
                delay = self.retry_backoff_seconds * (2**attempt)
                if delay:
                    await asyncio.sleep(delay)
        if last_error:
            raise last_error
        raise httpx.HTTPError("request failed")

    async def _stream_once(
        self, url: str, extra_headers: dict[str, str] | None = None
    ) -> tuple[httpx.Response, bytes, bool]:
        limit = ASSET_MAX_BYTES if extra_headers is not None else self.max_bytes
        async with self._client.stream("GET", url, headers=extra_headers or None) as response:
            chunks: list[bytes] = []
            size = 0
            truncated = False
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > limit:
                    truncated = True
                    remaining = limit - (size - len(chunk))
                    if remaining > 0:
                        chunks.append(chunk[:remaining])
                    break
                chunks.append(chunk)
            # Buffer headers/status onto a detached response-like object.
            response._content = b"".join(chunks)  # noqa: SLF001 - needed after stream close
            return response, b"".join(chunks), truncated


class MappingFetcher:
    """Deterministic fetcher for tests and local fixtures."""

    def __init__(
        self,
        pages: dict[str, dict[str, Any]],
        *,
        resolver: Resolver | None = None,
        user_agent: str = "SEOPlatformBot/1.0",
    ) -> None:
        self.pages = pages
        self.resolver = resolver
        self.user_agent = user_agent
        self.calls: list[str] = []

    async def aclose(self) -> None:
        return None

    async def fetch(
        self,
        url: str,
        *,
        purpose: str = "page",
        check_robots: bool = True,
    ) -> FetchResult:
        del purpose, check_robots
        normalized = normalize_url(url) or url
        self.calls.append(normalized)
        try:
            validate_public_target(normalized, resolver=self.resolver)
        except TargetBlockedError as exc:
            return FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=None,
                error=str(exc),
                blocked_reason="ssrf_blocked",
            )
        payload = self.pages.get(normalized) or self.pages.get(url)
        if payload is None:
            return FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=404,
                headers={"content-type": "text/plain"},
                content=b"not found",
                content_type="text/plain",
            )
        if payload.get("error"):
            return FetchResult(
                requested_url=normalized,
                final_url=normalized,
                status_code=payload.get("status_code"),
                error=str(payload.get("error")),
                blocked_reason=payload.get("blocked_reason"),
            )
        status = int(payload.get("status_code", 200))
        headers = {key.lower(): value for key, value in payload.get("headers", {}).items()}
        body = payload.get("content", b"")
        if isinstance(body, str):
            body = body.encode("utf-8")
        content_type = payload.get("content_type") or headers.get("content-type", "text/html")
        location = payload.get("location") or headers.get("location")
        chain: list[dict[str, Any]] = []
        final_url = normalized
        if status in {301, 302, 303, 307, 308} and location:
            chain.append({"url": normalized, "status_code": status, "location": location})
            next_url = normalize_url(urljoin(normalized, location))
            if next_url:
                redirected = await self.fetch(next_url, purpose="page")
                redirected.requested_url = normalized
                redirected.redirect_chain = chain + redirected.redirect_chain
                return redirected
        return FetchResult(
            requested_url=normalized,
            final_url=final_url,
            status_code=status,
            headers=headers,
            content=body,
            content_type=content_type,
            redirect_chain=chain,
        )
