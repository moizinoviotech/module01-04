"""Verify discovered keywords against indexed crawler page content."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    phrase_matches,
    seed_tokens_match,
)


def page_content_text(page: dict[str, Any]) -> str:
    headings = " ".join(
        item
        for values in (page.get("headings") or {}).values()
        for item in values
    )
    return " ".join(
        part
        for part in [
            page.get("title") or "",
            page.get("meta_description") or "",
            headings,
            page.get("body_text") or "",
        ]
        if part
    )


def keyword_appears_on_page(keyword: str, page: dict[str, Any]) -> bool:
    """Return True when the keyword is present as whole tokens in page content."""
    text = page_content_text(page)
    return phrase_matches(keyword, text) or seed_tokens_match(keyword, text)


def verify_keyword_against_pages(
    keyword: str,
    pages: list[dict[str, Any]],
    *,
    source_pages: list[dict[str, Any]] | None = None,
) -> bool:
    """Keep a keyword only when at least one source or candidate page contains it."""
    pages_by_id = {str(page.get("page_id")): page for page in pages if page.get("page_id")}
    candidates: list[dict[str, Any]] = []
    for source in source_pages or []:
        page = pages_by_id.get(str(source.get("page_id") or ""))
        if page:
            candidates.append(page)
    if not candidates:
        candidates = pages
    return any(keyword_appears_on_page(keyword, page) for page in candidates)


def filter_verified_keywords(
    items: list[dict[str, Any]],
    pages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    verified: list[dict[str, Any]] = []
    for item in items:
        keyword = str(item.get("normalized_keyword") or item.get("keyword") or "")
        if keyword and verify_keyword_against_pages(
            keyword,
            pages,
            source_pages=item.get("source_pages") or item.get("sources") or [],
        ):
            verified.append({**item, "verified": True, "verification": "crawler_page_content"})
    return verified
