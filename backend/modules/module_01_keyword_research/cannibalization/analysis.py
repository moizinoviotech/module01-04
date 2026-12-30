"""Cannibalization detection from indexed page overlap."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import discover_keywords_from_pages
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    content_tokens,
    domain_matches,
    jaccard,
    normalize_keyword,
    phrase_matches,
    sequence_similarity,
    url_matches_domain,
)


def phrase_in_primary_fields(keyword: str, page: dict[str, Any]) -> bool:
    headings = " ".join(item for values in (page.get("headings") or {}).values() for item in values)
    return phrase_matches(keyword, page.get("title")) or phrase_matches(keyword, headings)


def detect_cannibalization(domain: str, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find potential competing URLs. Shared keywords alone are not enough."""
    domain_pages = [
        page
        for page in pages
        if domain_matches(page.get("hostname"), domain) or url_matches_domain(page.get("url"), domain)
    ]
    keyword_pages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    extracted = discover_keywords_from_pages(domain_pages)
    page_by_id = {page.get("page_id"): page for page in domain_pages}
    for item in extracted:
        if len(item.get("normalized_keyword") or "") < 5:
            continue
        for source in item.get("source_pages") or []:
            page = page_by_id.get(source.get("page_id"))
            if page:
                keyword_pages[item["normalized_keyword"]].append(page)

    cases: list[dict[str, Any]] = []
    for keyword, matched in keyword_pages.items():
        unique = {page["url"]: page for page in matched if page.get("url")}
        if len(unique) < 2:
            continue
        urls = [
            page
            for page in unique.values()
            if phrase_in_primary_fields(keyword, page)
        ]
        if len(urls) < 2:
            continue
        competing_map: dict[str, dict[str, Any]] = {}
        best_similarity = 0.0
        title_overlap = False
        for index, left in enumerate(urls):
            for right in urls[index + 1 :]:
                title_sim = sequence_similarity(
                    normalize_keyword(left.get("title")),
                    normalize_keyword(right.get("title")),
                )
                heading_left = content_tokens(
                    " ".join(item for values in (left.get("headings") or {}).values() for item in values)
                )
                heading_right = content_tokens(
                    " ".join(item for values in (right.get("headings") or {}).values() for item in values)
                )
                heading_sim = jaccard(heading_left, heading_right)
                body_sim = jaccard(content_tokens(left.get("body_text")), content_tokens(right.get("body_text")))
                similarity = max(title_sim, heading_sim, body_sim)
                if title_sim >= 0.45 or heading_sim >= 0.35:
                    title_overlap = True
                if similarity >= 0.28 and (title_sim >= 0.35 or heading_sim >= 0.25 or body_sim >= 0.40):
                    best_similarity = max(best_similarity, similarity)
                    competing_map[str(left.get("url"))] = left
                    competing_map[str(right.get("url"))] = right
        competing = list(competing_map.values())
        if len(competing) < 2 or not title_overlap:
            continue
        severity = "high" if best_similarity >= 0.55 else "medium" if best_similarity >= 0.40 else "low"
        cases.append(
            {
                "domain": domain,
                "keyword": keyword,
                "normalized_keyword": keyword,
                "similarity": round(best_similarity, 3),
                "severity": severity,
                "evidence": {
                    "reason": "Multiple URLs share the keyword and overlapping title, heading, or content signals.",
                    "url_count": len(competing),
                    "ranking_data": "unavailable",
                },
                "urls": [
                    {
                        "url": page.get("url"),
                        "title": page.get("title"),
                        "ranking_position": None,
                        "ranking_status": "unavailable",
                    }
                    for page in competing
                ],
            }
        )
    cases.sort(key=lambda item: (-item["similarity"], item["keyword"]))
    return cases
