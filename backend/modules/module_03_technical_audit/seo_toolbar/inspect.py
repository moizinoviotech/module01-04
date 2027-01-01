"""AH-M10 SEO toolbar inspection and focused checkers.

Everything is measured from the crawler index: the toolbar snapshot, the quick checkers,
and the audit comparison all read the same underlying data with recorded timestamps.
"""
from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlparse

CRAWL_TIME_DIFFERENCE_THRESHOLD_HOURS = 24


def norm_url(url: str | None) -> str:
    return str(url or "").strip().rstrip("/")


def host_of(url: str | None) -> str:
    return (urlparse(str(url or "")).hostname or "").lower().removeprefix("www.")


def toolbar_snapshot(
    url: str,
    page: dict[str, Any] | None,
    links: list[dict[str, Any]],
    body_text: str,
) -> dict[str, Any]:
    """SEO information for one page, like a browser toolbar would show."""
    target = norm_url(url)
    if not page:
        return {
            "url": target,
            "status": "not_in_index",
            "disclaimer": "This URL is not in the crawler index. Crawl it first.",
        }
    outlinks = [link for link in links if norm_url(link.get("source_url")) == target]
    internal = [link for link in outlinks if host_of(link.get("target_url")) == host_of(target)]
    external = [link for link in outlinks if host_of(link.get("target_url")) != host_of(target)]
    inbound = [link for link in links if norm_url(link.get("target_url")) == target and norm_url(link.get("source_url")) != target]
    words = len(re.findall(r"\w+", body_text or ""))
    status_code = page.get("http_status")
    checks = {
        "reachable": status_code is not None and int(status_code) < 400,
        "has_title": bool(page.get("title")),
        "has_meta_description": bool(page.get("meta_description")),
        "has_canonical": bool(page.get("canonical_url")),
        "title_length_ok": bool(page.get("title")) and len(str(page.get("title"))) <= 60,
    }
    return {
        "url": target,
        "status": "ok",
        "http_status": status_code,
        "title": page.get("title") or "",
        "meta_description": page.get("meta_description") or "",
        "canonical_url": page.get("canonical_url") or "",
        "heading_count": sum(len(values) for values in (page.get("headings") or {}).values()),
        "word_count": words,
        "links": {"internal": len(internal), "external": len(external), "inbound": len(inbound)},
        "crawled_at": page.get("last_crawled_at") or page.get("crawled_at"),
        "checks": checks,
    }


def check_keyword(page: dict[str, Any] | None, body_text: str, keyword: str) -> dict[str, Any]:
    if not page:
        return {"status": "not_in_index", "keyword": keyword}
    needle = (keyword or "").strip().lower()
    title = str(page.get("title") or "").lower()
    headings = " ".join(
        item for values in (page.get("headings") or {}).values() for item in values
    ).lower()
    body = (body_text or "").lower()
    return {
        "status": "ok",
        "keyword": keyword,
        "in_title": needle in title,
        "in_headings": needle in headings,
        "in_body": needle in body,
        "occurrences": body.count(needle) if needle else 0,
    }


def check_backlinks(url: str, links: list[dict[str, Any]]) -> dict[str, Any]:
    target_host = host_of(url)
    target_page = norm_url(url)
    from urllib.parse import urlparse as _urlparse

    path = _urlparse(str(url or "")).path.strip("/")
    page_mode = bool(path)  # a URL with a page path checks that page; a bare host checks the domain
    referring: set[str] = set()
    inbound = 0
    dofollow = 0
    for link in links:
        source = norm_url(link.get("source_url"))
        target = norm_url(link.get("target_url"))
        matches = target == target_page if page_mode else bool(target_host) and host_of(target) == target_host
        if not matches or host_of(source) == target_host:
            continue
        inbound += 1
        referring.add(host_of(source))
        if not link.get("nofollow"):
            dofollow += 1
    score = round(min(100.0, 40.0 * math.log10(1 + len(referring)) + 15.0 * math.log10(1 + inbound) + 8.0 * math.log10(1 + dofollow)), 2)
    return {
        "target": url,
        "inbound_links": inbound,
        "referring_domains": len(referring),
        "dofollow_links": dofollow,
        "internal_strength": score if inbound else None,
        "strength_status": "estimated" if inbound else "unavailable",
        "referring_sample": sorted(referring)[:10],
    }


def check_broken_links(url: str, links: list[dict[str, Any]], error_urls: set[str], page_statuses: dict[str, int]) -> dict[str, Any]:
    target = norm_url(url)
    broken = []
    for link in links:
        if norm_url(link.get("source_url")) != target:
            continue
        dest = norm_url(link.get("target_url"))
        status = page_statuses.get(dest)
        reason = None
        if status is not None and int(status) >= 400:
            reason = f"http_{status}"
        elif dest in error_urls:
            reason = "fetch_failed"
        if reason:
            broken.append({"url": dest, "reason": reason, "anchor": link.get("anchor_text") or ""})
    return {"page": target, "broken_links": broken, "broken_count": len(broken)}


def check_authority(domain: str, links: list[dict[str, Any]]) -> dict[str, Any]:
    return check_backlinks(f"https://{host_of(domain) or domain}/", links)


def crawl_time_difference(toolbar_crawled_at: str | None, audit_crawled_at: str | None) -> dict[str, Any]:
    """Flag differences in crawl time between the toolbar snapshot and the audit row."""
    if not toolbar_crawled_at or not audit_crawled_at:
        return {
            "comparable": bool(toolbar_crawled_at and audit_crawled_at),
            "difference_hours": None,
            "crawl_times_differ": False,
            "reason": "missing_timestamp" if not (toolbar_crawled_at and audit_crawled_at) else None,
        }
    from datetime import datetime

    def _parse(value: str) -> datetime:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))

    try:
        delta = abs((_parse(toolbar_crawled_at) - _parse(audit_crawled_at)).total_seconds()) / 3600.0
    except ValueError:
        return {"comparable": False, "difference_hours": None, "crawl_times_differ": False, "reason": "unparseable_timestamp"}
    differ = delta > CRAWL_TIME_DIFFERENCE_THRESHOLD_HOURS
    return {
        "comparable": True,
        "difference_hours": round(delta, 2),
        "crawl_times_differ": differ,
        "reason": (
            f"crawl times differ by {round(delta, 1)} hours (threshold {CRAWL_TIME_DIFFERENCE_THRESHOLD_HOURS}h)"
            if differ
            else "crawl times match within threshold"
        ),
    }
