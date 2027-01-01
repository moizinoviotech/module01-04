"""AH-M05 Unlinked mentions and link prospects detection.

Everything is measured from indexed crawler pages and links. Nothing is invented.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from modules.module_02_backlinks.dr_ur.ratings import hostname_of, normalize_domain


def brand_search_name(brand: str, domain: str | None = None) -> str:
    """Use the name people write on pages. hp.com -> hp when it is a hostname."""
    text = (brand or "").strip()
    if not text:
        return ""
    looks_like_host = "://" in text or "/" in text or "." in text
    host = normalize_domain(text) if looks_like_host else ""
    if host:
        label = host.split(".")[0]
        tracked = normalize_domain(domain or "")
        if len(label) >= 2 and (not tracked or host == tracked or tracked.endswith(f".{host}") or host.endswith(f".{tracked}")):
            return label
        if len(label) >= 2 and looks_like_host:
            return label
    return text


def _host_matches(url: str | None, domain: str) -> bool:
    host = hostname_of(str(url or "")) or ""
    if not host or not domain:
        return False
    return host == domain or host.endswith(f".{domain}")


def _page_fields(page: dict[str, Any]) -> dict[str, Any]:
    headings = " ".join(item for values in (page.get("headings") or {}).values() for item in values)
    return {
        "url": str(page.get("url") or ""),
        "domain": normalize_domain(page.get("url") or ""),
        "title": page.get("title") or "",
        "headings": headings,
        "body": (page.get("body_text") or "")[:200000],
    }


def mention_locations(brand: str, page: dict[str, Any]) -> dict[str, bool]:
    """Where the brand phrase appears on the page."""
    fields = _page_fields(page)
    needle = (brand or "").strip().lower()
    if len(needle) < 2:
        return {"title": False, "headings": False, "body": False}
    return {
        "title": needle in fields["title"].lower(),
        "headings": needle in fields["headings"].lower(),
        "body": needle in fields["body"].lower(),
    }


def mention_snippet(brand: str, page: dict[str, Any], width: int = 160) -> str | None:
    fields = _page_fields(page)
    needle = (brand or "").strip().lower()
    for text in (fields["headings"], fields["body"]):
        lowered = text.lower()
        index = lowered.find(needle)
        if index >= 0:
            start = max(0, index - width // 3)
            end = min(len(text), index + len(needle) + width)
            return " ".join(text[start:end].split())
    return None


def _page_links_to(page_url: str, links: list[dict[str, Any]], domain: str) -> bool:
    normalized = (page_url or "").rstrip("/")
    for link in links:
        source = str(link.get("source_url") or "").rstrip("/")
        if source != normalized:
            continue
        if _host_matches(str(link.get("target_url") or ""), domain):
            return True
    return False


def find_unlinked_mentions(
    brand: str,
    tracked_domain: str,
    pages: list[dict[str, Any]],
    links: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Pages that mention the brand but do not link to the tracked domain."""
    needle = (brand or "").strip().lower()
    target = normalize_domain(tracked_domain)
    if len(needle) < 2 or not target:
        return []
    found: dict[str, dict[str, Any]] = {}
    for page in pages:
        fields = _page_fields(page)
        if not fields["url"] or fields["domain"] == target:
            continue  # pages on the tracked site itself are not outreach prospects
        locations = mention_locations(brand, page)
        if not any(locations.values()):
            continue
        if _page_links_to(fields["url"], links, target):
            continue
        found[fields["url"]] = {
            "page_url": fields["url"],
            "page_domain": fields["domain"],
            "page_title": fields["title"],
            "mention_in": [name for name, hit in locations.items() if hit],
            "snippet": mention_snippet(brand, page),
        }
    return sorted(found.values(), key=lambda item: (item["page_domain"], item["page_url"]))


def find_link_prospects(
    competitors: list[str],
    pages: list[dict[str, Any]],
    links: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Pages that link to competitor sites, deduplicated by source domain.

    One prospect per source domain per competitor: dofollow beats nofollow,
    then the link seen most recently wins.
    """
    competitor_set = {normalize_domain(item) for item in competitors if normalize_domain(item)}
    if not competitor_set:
        return []
    page_by_url = {(str(page.get("url") or "")).rstrip("/"): page for page in pages if page.get("url")}
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for link in links:
        target_url = str(link.get("target_url") or "")
        competitor = next((c for c in competitor_set if _host_matches(target_url, c)), None)
        if not competitor:
            continue
        source_url = str(link.get("source_url") or "")
        source_domain = normalize_domain(source_url)
        if not source_url or not source_domain or source_domain in competitor_set:
            continue
        nofollow = bool(link.get("nofollow"))
        seen = str(link.get("last_seen_at") or link.get("first_seen_at") or "")
        page = page_by_url.get(source_url.rstrip("/")) or {}
        candidate = {
            "source_url": source_url,
            "source_domain": source_domain,
            "source_title": page.get("title") or "",
            "competitor_domain": competitor,
            "competitor_url": target_url,
            "anchor_text": link.get("anchor_text") or "",
            "rel": link.get("rel") or ("nofollow" if nofollow else ""),
            "nofollow": nofollow,
            "last_seen_at": seen,
        }
        key = (competitor, source_domain)
        current = best.get(key)
        if current is None or (not nofollow and current["nofollow"]) or (
            nofollow == current["nofollow"] and seen > current["last_seen_at"]
        ):
            best[key] = candidate
    return sorted(best.values(), key=lambda item: (item["competitor_domain"], item["source_domain"]))


def linked_mentions(
    mentions: list[dict[str, Any]],
    links: list[dict[str, Any]],
    tracked_domain: str,
) -> list[str]:
    """Pages that used to be unlinked mentions but now link to the tracked domain."""
    target = normalize_domain(tracked_domain)
    return [
        item["page_url"]
        for item in mentions
        if item.get("status") == "open" and _page_links_to(str(item.get("page_url") or ""), links, target)
    ]
