"""Shared crawl engine used by the global crawler and Site Audit crawler."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from shared.crawler.data_reuse import (
    content_hash,
    detect_content_change,
    recrawl_interval_hours,
    should_reuse_page,
)
from shared.crawler.models import CrawlOutcome, CrawlPolicy, utcnow
from shared.crawler.parser import parse_html
from shared.crawler.renderer import html_needs_render
from shared.crawler.robots import RobotsClient
from shared.crawler.runtime import get_renderer, get_resolver
from shared.crawler.safety import TargetBlockedError, validate_public_target
from shared.crawler.scheduler import DomainScheduler
from shared.crawler.statuses import (
    BLOCKED_BY_ROBOTS,
    BLOCKED_BY_SSRF,
    FAILED,
    FETCHED_SUCCESSFULLY,
    ROBOTS_UNAVAILABLE,
    SKIPPED,
)
from shared.crawler.store import CrawlStore
from shared.crawler.url_discovery import discover_from_page, in_scope
from shared.crawler.url_normalizer import hostname_of, is_homepage, normalize_url, origin_of


class SharedCrawlEngine:
    """Fetch, parse, and reuse one URL while honoring robots and politeness."""

    def __init__(
        self,
        *,
        store: CrawlStore,
        fetcher: Any,
        policy: CrawlPolicy,
        scheduler: DomainScheduler | None = None,
        robots_client: RobotsClient | None = None,
        renderer: Any | None = None,
    ) -> None:
        self.store = store
        self.fetcher = fetcher
        self.renderer = renderer
        self.policy = policy
        self.scheduler = scheduler or DomainScheduler(
            default_delay_seconds=policy.default_delay_seconds,
            urls_per_minute=policy.urls_per_minute,
        )
        self.robots = robots_client or RobotsClient(fetcher, policy.robots_token)

    def scope_allows(self, url: str) -> bool:
        if not self.policy.stay_on_host:
            return True
        return in_scope(url, self.policy.stay_on_host, self.policy.include_subdomains)

    async def crawl_url(
        self,
        url: str,
        *,
        depth: int = 0,
        allow_reuse: bool = True,
    ) -> CrawlOutcome:
        normalized = normalize_url(url)
        if not normalized:
            return CrawlOutcome(
                url=url,
                normalized_url=url,
                status=SKIPPED,
                error="invalid_url",
            )
        if self.policy.max_depth is not None and depth > self.policy.max_depth:
            return CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=SKIPPED,
                error="max_depth",
            )
        if not self.scope_allows(normalized):
            return CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=SKIPPED,
                error="out_of_scope",
            )
        try:
            validate_public_target(normalized, resolver=get_resolver())
        except TargetBlockedError as exc:
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=BLOCKED_BY_SSRF,
                error=str(exc),
            )
            await self._record_history(outcome)
            return outcome

        host = hostname_of(normalized) or urlparse(normalized).netloc
        allowed, robots_policy = await self.robots.allowed(normalized)
        if robots_policy.temporarily_unavailable():
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=ROBOTS_UNAVAILABLE,
                error=robots_policy.fetch_error or robots_policy.fetch_state,
            )
            await self._record_history(outcome)
            return outcome
        if not allowed:
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=BLOCKED_BY_ROBOTS,
                robots_blocked=True,
                error="robots_disallow",
            )
            await self._record_history(outcome)
            return outcome

        existing_page = await self.store.get_page_by_url(normalized)
        if allow_reuse and should_reuse_page(existing_page, self.policy.reuse_ttl_seconds):
            parsed = None
            html = existing_page.get("html") if existing_page else None
            if html:
                parsed = parse_html(html, normalized)
            discovered, external = ([], [])
            if parsed:
                discovered, external = discover_from_page(
                    parsed,
                    scope=self.scope_allows if self.policy.stay_on_host else None,
                    follow_nofollow=self.policy.follow_nofollow,
                )
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=FETCHED_SUCCESSFULLY,
                http_status=existing_page.get("http_status") if existing_page else None,
                final_url=existing_page.get("final_url") if existing_page else normalized,
                parsed=parsed,
                content_hash=existing_page.get("content_hash") if existing_page else None,
                reused=True,
                discovered_urls=discovered,
                external_urls=external if self.policy.discover_external else [],
            )
            await self._record_history(outcome)
            return outcome

        crawl_delay = robots_policy.crawl_delay()
        await self.scheduler.acquire(host, crawl_delay)
        fetch_result = None
        fetch_error = None
        try:
            fetch_result = await self.fetcher.fetch(normalized, purpose="page")
        except Exception as exc:
            fetch_result = None
            fetch_error = str(exc)
        finally:
            retry_after = None
            status_code = fetch_result.status_code if fetch_result else None
            if fetch_result and fetch_result.headers.get("retry-after"):
                try:
                    retry_after = float(fetch_result.headers["retry-after"])
                except ValueError:
                    retry_after = None
            await self.scheduler.release(
                host,
                crawl_delay=crawl_delay,
                status_code=status_code,
                retry_after=retry_after,
            )

        if fetch_result is None:
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=FAILED,
                error=fetch_error or "fetch_failed",
            )
            await self._record_history(outcome)
            return outcome

        if fetch_result.blocked_reason:
            status = BLOCKED_BY_SSRF if fetch_result.blocked_reason == "ssrf_blocked" else SKIPPED
            outcome = CrawlOutcome(
                url=url,
                normalized_url=normalized,
                status=status,
                http_status=fetch_result.status_code,
                final_url=fetch_result.final_url,
                redirect_chain=fetch_result.redirect_chain,
                error=fetch_result.error or fetch_result.blocked_reason,
            )
            await self._record_history(outcome)
            return outcome

        html = fetch_result.text if fetch_result.content else ""
        rendered = False
        should_render = self.policy.render_js or (html and html_needs_render(html))
        if (
            should_render
            and fetch_result.status_code
            and fetch_result.status_code < 400
        ):
            renderer = self.renderer or get_renderer()
            render_result = await renderer.render(
                fetch_result.final_url or normalized,
                user_agent=self.policy.user_agent,
            )
            if render_result.ok and render_result.content:
                fetch_result = render_result
                html = render_result.text
                rendered = True
        parsed = None
        page_hash = content_hash(html.encode("utf-8")) if html else (
            content_hash(fetch_result.content) if fetch_result.content else None
        )
        discovered: list[str] = []
        external: list[str] = []
        if html and fetch_result.status_code and fetch_result.status_code < 400:
            content_type = (fetch_result.content_type or "").lower()
            if "html" in content_type or html.lstrip().startswith("<"):
                parsed = parse_html(html, fetch_result.final_url or normalized)
                discovered, external = discover_from_page(
                    parsed,
                    scope=self.scope_allows if self.policy.stay_on_host else None,
                    follow_nofollow=self.policy.follow_nofollow,
                )
                if self.policy.cache_assets:
                    await self._cache_page_assets(parsed)

        previous_hash = existing_page.get("content_hash") if existing_page else None
        changed = detect_content_change(previous_hash, page_hash)
        status = FETCHED_SUCCESSFULLY
        if fetch_result.error:
            status = FAILED
        elif fetch_result.status_code and fetch_result.status_code >= 400:
            status = FAILED

        outcome = CrawlOutcome(
            url=url,
            normalized_url=normalized,
            status=status,
            http_status=fetch_result.status_code,
            final_url=fetch_result.final_url,
            redirect_chain=fetch_result.redirect_chain,
            parsed=parsed,
            content_hash=page_hash,
            reused=False,
            changed=changed,
            error=fetch_result.error,
            discovered_urls=discovered,
            external_urls=external,
            rendered=rendered,
        )
        await self._persist_page(outcome, html=html, host=host, depth=depth)
        await self._record_history(outcome)
        return outcome

    async def _persist_page(
        self,
        outcome: CrawlOutcome,
        *,
        html: str,
        host: str,
        depth: int,
    ) -> None:
        origin = origin_of(outcome.normalized_url)
        if origin:
            await self.store.upsert_website(origin, hostname=host)
        await self.store.upsert_domain(host, last_crawled_at=utcnow())
        url_row = await self.store.upsert_url(
            outcome.normalized_url,
            hostname=host,
            scheme=urlparse(outcome.normalized_url).scheme,
            source_crawler=self.policy.name,
            crawl_status=outcome.status,
            depth=depth,
            last_crawled_at=utcnow(),
            last_http_status=outcome.http_status,
        )
        previous = await self.store.latest_snapshot(url_row["id"])
        page_fields: dict[str, Any] = {
            "http_status": outcome.http_status,
            "final_url": outcome.final_url,
            "content_hash": outcome.content_hash,
            "html": html,
            "last_crawled_at": utcnow(),
            "source_crawler": self.policy.name,
            "redirect_chain": outcome.redirect_chain,
        }
        if outcome.status == FETCHED_SUCCESSFULLY:
            page_fields["last_successful_crawl_at"] = utcnow()
        if outcome.parsed:
            page_fields.update(
                {
                    "canonical_url": outcome.parsed.canonical_url,
                    "title": outcome.parsed.title,
                    "meta_description": outcome.parsed.meta_description,
                    "headings": outcome.parsed.headings,
                    "images": [
                        {"src": image.src, "alt": image.alt} for image in outcome.parsed.images
                    ],
                    "robots_meta": outcome.parsed.robots_meta,
                }
            )
            for link in outcome.parsed.links:
                await self.store.upsert_url(
                    link.url,
                    hostname=hostname_of(link.url),
                    scheme=urlparse(link.url).scheme,
                    source_crawler=self.policy.name,
                    crawl_status="discovered",
                )
                await self.store.upsert_link(
                    outcome.normalized_url,
                    link.url,
                    anchor_text=link.anchor_text,
                    rel=link.rel,
                    nofollow=link.nofollow,
                    is_internal=link.is_internal,
                    source_crawler=self.policy.name,
                )
        inlink_count = int((await self.store.get_url(outcome.normalized_url) or {}).get("inlink_count") or 0)
        interval = recrawl_interval_hours(
            is_homepage=is_homepage(outcome.normalized_url),
            inlink_count=inlink_count,
            changed_recently=outcome.changed,
        )
        page_fields["freshness_seconds"] = int(interval * 3600)
        page_fields["next_crawl_at"] = utcnow() + timedelta(hours=interval)
        await self.store.upsert_page(url_row["id"], **page_fields)
        await self.store.upsert_url(
            outcome.normalized_url,
            next_crawl_at=page_fields["next_crawl_at"],
            crawl_status=outcome.status,
        )
        if outcome.content_hash and (
            previous is None or previous.get("content_hash") != outcome.content_hash
        ):
            await self.store.add_snapshot(
                url_id=url_row["id"],
                content_hash=outcome.content_hash,
                http_status=outcome.http_status,
                title=outcome.parsed.title if outcome.parsed else None,
                source_crawler=self.policy.name,
            )

    async def _cache_page_assets(self, parsed: Any) -> None:
        assets: list[str] = []
        assets.extend(parsed.stylesheets)
        assets.extend(parsed.scripts)
        assets.extend(image.src for image in parsed.images)
        fetched = 0
        for asset_url in assets:
            if fetched >= self.policy.max_asset_fetches:
                break
            if not self.scope_allows(asset_url) and self.policy.stay_on_host:
                # Cross-host CDNs can still be cached if they pass SSRF checks.
                pass
            allowed, _ = await self.robots.allowed(asset_url)
            if not allowed:
                continue
            try:
                await self.fetcher.fetch(asset_url, purpose="asset")
                fetched += 1
            except Exception:
                continue

    async def _record_history(self, outcome: CrawlOutcome) -> None:
        url_row = await self.store.get_url(outcome.normalized_url)
        await self.store.add_history(
            url_id=url_row["id"] if url_row else None,
            normalized_url=outcome.normalized_url,
            source_crawler=self.policy.name,
            http_status=outcome.http_status,
            crawl_status=outcome.status,
            content_hash=outcome.content_hash,
            error=outcome.error,
            reused=outcome.reused,
        )
