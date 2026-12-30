"""Shared dataclasses used by the crawling engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class FetchResult:
    """Outcome of one HTTP fetch, including redirect history."""

    requested_url: str
    final_url: str
    status_code: int | None
    headers: dict[str, str] = field(default_factory=dict)
    content: bytes = b""
    content_type: str = ""
    redirect_chain: list[dict[str, Any]] = field(default_factory=list)
    elapsed_ms: int = 0
    error: str | None = None
    blocked_reason: str | None = None
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and self.status_code is not None and self.blocked_reason is None

    @property
    def text(self) -> str:
        if not self.content:
            return ""
        charset = "utf-8"
        content_type = self.content_type.lower()
        if "charset=" in content_type:
            charset = content_type.split("charset=", 1)[1].split(";")[0].strip() or "utf-8"
        try:
            return self.content.decode(charset, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")


@dataclass
class ParsedLink:
    url: str
    anchor_text: str = ""
    rel: str = ""
    nofollow: bool = False
    is_internal: bool = False


@dataclass
class ParsedImage:
    src: str
    alt: str = ""


@dataclass
class ParsedPage:
    url: str
    title: str = ""
    meta_description: str = ""
    canonical_url: str | None = None
    robots_meta: str = ""
    headings: dict[str, list[str]] = field(default_factory=dict)
    images: list[ParsedImage] = field(default_factory=list)
    links: list[ParsedLink] = field(default_factory=list)
    stylesheets: list[str] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    base_url: str | None = None


@dataclass
class CrawlPolicy:
    """Policy knobs that differ between the global crawler and Site Audit."""

    name: str
    user_agent: str
    robots_token: str
    concurrency: int = 2
    urls_per_minute: float = 30.0
    default_delay_seconds: float = 1.0
    max_urls: int | None = None
    max_depth: int | None = None
    reuse_ttl_seconds: int = 86400
    discover_external: bool = False
    stay_on_host: str | None = None
    include_subdomains: bool = False
    follow_nofollow: bool = False
    render_js: bool = False
    cache_assets: bool = True
    max_asset_fetches: int = 20


@dataclass
class CrawlOutcome:
    """Result of crawling a single URL through the shared engine."""

    url: str
    normalized_url: str
    status: str
    http_status: int | None = None
    final_url: str | None = None
    redirect_chain: list[dict[str, Any]] = field(default_factory=list)
    parsed: ParsedPage | None = None
    content_hash: str | None = None
    reused: bool = False
    changed: bool = False
    error: str | None = None
    robots_blocked: bool = False
    fetched_at: datetime = field(default_factory=utcnow)
    discovered_urls: list[str] = field(default_factory=list)
    external_urls: list[str] = field(default_factory=list)
    rendered: bool = False
