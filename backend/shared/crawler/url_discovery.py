"""Discover crawlable URLs from HTML pages, robots.txt, and sitemaps."""
from __future__ import annotations

import gzip
from collections.abc import Callable, Iterable
from typing import Any
from xml.etree import ElementTree

from shared.crawler.models import ParsedPage
from shared.crawler.url_normalizer import hostname_of, is_same_host, normalize_url

ScopeFn = Callable[[str], bool]


def in_scope(url: str, host: str | None, include_subdomains: bool = False) -> bool:
    if not host:
        return True
    return is_same_host(url, host, include_subdomains=include_subdomains)


def discover_from_page(
    parsed: ParsedPage,
    *,
    scope: ScopeFn | None = None,
    follow_nofollow: bool = False,
) -> tuple[list[str], list[str]]:
    """Return (in-scope URLs, external URLs) extracted from a parsed page."""
    internal: list[str] = []
    external: list[str] = []
    seen: set[str] = set()
    for link in parsed.links:
        if link.nofollow and not follow_nofollow:
            continue
        url = link.url
        if url in seen:
            continue
        seen.add(url)
        if scope is None or scope(url):
            internal.append(url)
        else:
            external.append(url)
    if parsed.canonical_url and parsed.canonical_url not in seen:
        if scope is None or scope(parsed.canonical_url):
            internal.append(parsed.canonical_url)
    return internal, external


def sitemap_urls_from_robots(robots_text: str, origin: str) -> list[str]:
    found: list[str] = []
    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line.lower().startswith("sitemap:"):
            continue
        value = line.split(":", 1)[1].strip()
        normalized = normalize_url(value, origin)
        if normalized and normalized not in found:
            found.append(normalized)
    default_sitemap = normalize_url("/sitemap.xml", origin)
    if default_sitemap and default_sitemap not in found:
        found.append(default_sitemap)
    return found


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def maybe_decompress(content: bytes, content_type: str = "") -> bytes:
    if content.startswith(b"\x1f\x8b") or "gzip" in content_type.lower():
        try:
            return gzip.decompress(content)
        except OSError:
            return content
    return content


def parse_sitemap(content: bytes | str, content_type: str = "") -> tuple[list[str], list[str]]:
    """Parse a sitemap or sitemap index.

    Returns (page_urls, nested_sitemap_urls).
    """
    if isinstance(content, bytes):
        text = maybe_decompress(content, content_type).decode("utf-8", errors="replace")
    else:
        text = content
    page_urls: list[str] = []
    nested: list[str] = []
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return page_urls, nested

    root_name = _local_name(root.tag).lower()
    if root_name == "sitemapindex":
        for node in root:
            if _local_name(node.tag).lower() != "sitemap":
                continue
            for child in node:
                if _local_name(child.tag).lower() == "loc" and child.text:
                    normalized = normalize_url(child.text.strip())
                    if normalized:
                        nested.append(normalized)
        return page_urls, nested

    for node in root.iter():
        if _local_name(node.tag).lower() != "loc" or not node.text:
            continue
        normalized = normalize_url(node.text.strip())
        if normalized:
            page_urls.append(normalized)
    return page_urls, nested


def unique_normalized(urls: Iterable[str], base_url: str | None = None) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in urls:
        normalized = normalize_url(raw, base_url)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return ordered


def host_of(url: str) -> str | None:
    return hostname_of(url)


async def discover_sitemap_page_urls(
    fetcher: Any,
    start_url: str,
    *,
    robots_allowed=None,
    host: str | None = None,
) -> list[str]:
    """Discover page URLs from robots.txt sitemaps and sitemap indexes."""
    from shared.crawler.url_normalizer import origin_of

    origin = origin_of(start_url)
    if not origin:
        return []
    candidates: list[str] = []
    robots_result = await fetcher.fetch(f"{origin}/robots.txt", purpose="robots")
    if robots_result.ok and robots_result.status_code and robots_result.status_code < 400:
        candidates.extend(sitemap_urls_from_robots(robots_result.text, origin))
    else:
        default_sitemap = normalize_url("/sitemap.xml", origin)
        if default_sitemap:
            candidates.append(default_sitemap)
    pending = unique_normalized(candidates)
    seen_sitemaps: set[str] = set()
    pages: list[str] = []
    while pending:
        sitemap_url = pending.pop(0)
        if sitemap_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sitemap_url)
        if host and hostname_of(sitemap_url) != host:
            continue
        if robots_allowed is not None:
            allowed = await robots_allowed(sitemap_url)
            if not allowed:
                continue
        result = await fetcher.fetch(sitemap_url, purpose="sitemap")
        if not result.content or (result.status_code and result.status_code >= 400):
            continue
        found_pages, nested = parse_sitemap(result.content, result.content_type)
        for nested_url in nested:
            if nested_url not in seen_sitemaps:
                pending.append(nested_url)
        for page_url in found_pages:
            if host and hostname_of(page_url) != host:
                continue
            if page_url not in pages:
                pages.append(page_url)
    return pages
