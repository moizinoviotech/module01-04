"""Build and store project-specific Site Audit crawl results."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from shared.crawler.models import CrawlOutcome
from shared.crawler.store import CrawlStore


def issues_for_outcome(outcome: CrawlOutcome) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    if outcome.robots_blocked:
        issues.append({"code": "blocked_by_robots", "message": "URL is disallowed by robots.txt"})
    if outcome.http_status and outcome.http_status >= 400:
        issues.append({"code": "http_error", "message": f"HTTP status {outcome.http_status}"})
    if outcome.redirect_chain:
        issues.append({"code": "redirect", "message": "URL redirected to another location"})
    parsed = outcome.parsed
    if parsed:
        if not parsed.title:
            issues.append({"code": "missing_title", "message": "Page is missing a title tag"})
        if not parsed.meta_description:
            issues.append(
                {"code": "missing_meta_description", "message": "Page is missing a meta description"}
            )
        if not parsed.headings.get("h1"):
            issues.append({"code": "missing_h1", "message": "Page is missing an H1 heading"})
        for image in parsed.images:
            if not image.alt:
                issues.append(
                    {
                        "code": "image_missing_alt",
                        "message": f"Image is missing alt text: {image.src}",
                    }
                )
    return issues


def serialize_outcome(outcome: CrawlOutcome) -> dict[str, Any]:
    parsed = outcome.parsed
    internal_links = []
    external_links = []
    if parsed:
        internal_links = [link.url for link in parsed.links if link.is_internal]
        external_links = [link.url for link in parsed.links if not link.is_internal]
    return {
        "url": outcome.normalized_url,
        "final_url": outcome.final_url,
        "http_status": outcome.http_status,
        "redirect_chain": outcome.redirect_chain,
        "canonical_url": parsed.canonical_url if parsed else None,
        "title": parsed.title if parsed else None,
        "meta_description": parsed.meta_description if parsed else None,
        "headings": parsed.headings if parsed else {},
        "images": [{"src": image.src, "alt": image.alt} for image in parsed.images] if parsed else [],
        "internal_links": internal_links,
        "external_links": external_links,
        "content_hash": outcome.content_hash,
        "reused": outcome.reused,
        "changed": outcome.changed,
        "rendered": outcome.rendered,
        "status": outcome.status,
        "error": outcome.error,
        "issues": issues_for_outcome(outcome),
    }


def apply_crawl_wide_issues(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add duplicate metadata and broken-link issues after the crawl finishes."""
    titles: dict[str, list[str]] = defaultdict(list)
    descriptions: dict[str, list[str]] = defaultdict(list)
    status_by_url: dict[str, int | None] = {}
    for row in results:
        payload = row.get("payload") or row
        url = payload.get("url") or row.get("normalized_url")
        status_by_url[url] = payload.get("http_status")
        title = (payload.get("title") or "").strip()
        description = (payload.get("meta_description") or "").strip()
        if title:
            titles[title].append(url)
        if description:
            descriptions[description].append(url)

    updated: list[dict[str, Any]] = []
    for row in results:
        payload = dict(row.get("payload") or row)
        issues = list(payload.get("issues") or [])
        title = (payload.get("title") or "").strip()
        description = (payload.get("meta_description") or "").strip()
        if title and len(titles[title]) > 1:
            issues.append(
                {
                    "code": "duplicate_title",
                    "message": f"Title is duplicated on {len(titles[title])} pages",
                }
            )
        if description and len(descriptions[description]) > 1:
            issues.append(
                {
                    "code": "duplicate_meta_description",
                    "message": f"Meta description is duplicated on {len(descriptions[description])} pages",
                }
            )
        broken = []
        for link in payload.get("internal_links") or []:
            status = status_by_url.get(link)
            if status is not None and int(status) >= 400:
                broken.append(link)
                issues.append(
                    {
                        "code": "broken_internal_link",
                        "message": f"Internal link returns HTTP {status}: {link}",
                    }
                )
        payload["broken_links"] = broken
        payload["issues"] = issues
        new_row = dict(row)
        new_row["payload"] = payload
        updated.append(new_row)
    return updated


async def save_audit_result(
    store: CrawlStore,
    *,
    crawl_id: str,
    outcome: CrawlOutcome,
) -> dict[str, Any]:
    payload = serialize_outcome(outcome)
    await store.upsert_project_crawl_url(
        crawl_id,
        outcome.normalized_url,
        http_status=outcome.http_status,
        crawl_status=outcome.status,
        reused=outcome.reused,
        payload=payload,
    )
    return await store.add_audit_result(
        project_crawl_id=crawl_id,
        normalized_url=outcome.normalized_url,
        http_status=outcome.http_status,
        title=payload.get("title"),
        meta_description=payload.get("meta_description"),
        canonical_url=payload.get("canonical_url"),
        payload=payload,
    )
