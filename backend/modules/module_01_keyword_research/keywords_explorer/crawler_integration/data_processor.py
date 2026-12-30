"""Normalize crawler page records into keyword-ready documents."""
from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup

from modules.module_01_keyword_research.keywords_explorer.constants import BODY_TOKEN_LIMIT
from modules.module_01_keyword_research.keywords_explorer.text_utils import tokenize


_NOISE_ROLES = {"navigation", "banner", "contentinfo", "complementary", "search"}


def html_to_text(html: str | None) -> str:
    """Extract visible text from crawler HTML without storing a second copy."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]):
        tag.decompose()
    for tag in list(soup.find_all(True)):
        attrs = getattr(tag, "attrs", None) or {}
        role = str(attrs.get("role") or "").strip().lower()
        if role in _NOISE_ROLES:
            tag.decompose()
    return soup.get_text(" ", strip=True)


def flatten_headings(headings: Any) -> dict[str, list[str]]:
    """Accept crawler heading JSON or missing/invalid values."""
    result = {f"h{level}": [] for level in range(1, 7)}
    if not headings:
        return result
    if isinstance(headings, str):
        return result
    if not isinstance(headings, dict):
        return result
    for level in range(1, 7):
        values = headings.get(f"h{level}") or headings.get(str(level)) or []
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, list):
            continue
        result[f"h{level}"] = [str(item).strip() for item in values if str(item).strip()]
    return result


def enrich_page(
    page: dict[str, Any],
    url_row: dict[str, Any] | None,
    domain_row: dict[str, Any] | None,
) -> dict[str, Any]:
    """Join a crawler page with its URL and domain metadata."""
    headings = flatten_headings(page.get("headings"))
    html = page.get("html") or ""
    body_text = html_to_text(html)
    body_tokens = tokenize(body_text)[:BODY_TOKEN_LIMIT]
    url_value = (
        (url_row or {}).get("normalized_url")
        or page.get("normalized_url")
        or page.get("final_url")
        or page.get("canonical_url")
        or ""
    )
    hostname = (
        (url_row or {}).get("hostname")
        or (domain_row or {}).get("hostname")
        or ""
    )
    return {
        "page_id": str(page.get("id") or ""),
        "url_id": str(page.get("url_id") or (url_row or {}).get("id") or "") or None,
        "domain_id": str(
            (domain_row or {}).get("id") or (url_row or {}).get("domain_id") or ""
        )
        or None,
        "url": url_value,
        "hostname": hostname,
        "title": page.get("title") or "",
        "meta_description": page.get("meta_description") or "",
        "headings": headings,
        "html": html,
        "body_text": body_text,
        "body_tokens": body_tokens,
        "http_status": page.get("http_status"),
        "inlink_count": (url_row or {}).get("inlink_count"),
        "domain_url_count": (domain_row or {}).get("url_count"),
        "last_crawled_at": page.get("last_crawled_at"),
    }


def page_content_blob(page: dict[str, Any]) -> str:
    """Build a lowercase content blob from title, meta, headings, and body."""
    heading_text = " ".join(
        item
        for values in (page.get("headings") or {}).values()
        for item in values
    )
    parts = [
        page.get("title") or "",
        page.get("meta_description") or "",
        heading_text,
        page.get("body_text") or "",
    ]
    return " ".join(part for part in parts if part).lower()


def page_search_blob(page: dict[str, Any]) -> str:
    """Build a lowercase search blob from page content. URL tokens are excluded."""
    return page_content_blob(page)
