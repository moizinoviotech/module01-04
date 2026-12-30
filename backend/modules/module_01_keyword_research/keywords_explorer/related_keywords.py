"""Identify related keywords with lightweight local text similarity."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import SCORE_METHOD_RELATED
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    content_tokens,
    jaccard,
    normalize_keyword,
    sequence_similarity,
)


def _page_ids(keyword: dict[str, Any]) -> set[str]:
    pages = keyword.get("source_pages") or keyword.get("sources") or []
    ids = set()
    for page in pages:
        page_id = page.get("page_id") if isinstance(page, dict) else page
        if page_id:
            ids.add(str(page_id))
    for page_id in keyword.get("page_ids") or []:
        ids.add(str(page_id))
    return ids


def relatedness_score(left: dict[str, Any], right: dict[str, Any]) -> float:
    """Return an internally calculated relatedness score from 0 to 100."""
    left_text = normalize_keyword(left.get("normalized_keyword") or left.get("keyword"))
    right_text = normalize_keyword(right.get("normalized_keyword") or right.get("keyword"))
    if not left_text or not right_text or left_text == right_text:
        return 0.0
    token_score = jaccard(content_tokens(left_text), content_tokens(right_text))
    text_score = sequence_similarity(left_text, right_text)
    left_pages = _page_ids(left)
    right_pages = _page_ids(right)
    page_score = 0.0
    if left_pages or right_pages:
        union = left_pages | right_pages
        page_score = len(left_pages & right_pages) / len(union) if union else 0.0
    intent_bonus = 0.0
    if left.get("intent") and left.get("intent") == right.get("intent"):
        intent_bonus = 0.05
    cluster_bonus = 0.0
    if left.get("cluster_id") and left.get("cluster_id") == right.get("cluster_id"):
        cluster_bonus = 0.10
    score = (
        0.40 * token_score
        + 0.25 * text_score
        + 0.25 * page_score
        + intent_bonus
        + cluster_bonus
    )
    return round(min(100.0, max(0.0, score * 100.0)), 2)


def find_related_keywords(
    target: dict[str, Any],
    candidates: list[dict[str, Any]],
    *,
    limit: int = 20,
    min_score: float = 15.0,
) -> list[dict[str, Any]]:
    """Rank related keywords by shared terms, similarity, and co-occurrence."""
    related: list[dict[str, Any]] = []
    target_id = str(target.get("id") or "")
    for candidate in candidates:
        if str(candidate.get("id") or "") == target_id:
            continue
        score = relatedness_score(target, candidate)
        if score < min_score:
            continue
        related.append(
            {
                "id": candidate.get("id"),
                "keyword": candidate.get("keyword"),
                "normalized_keyword": candidate.get("normalized_keyword"),
                "relatedness_score": score,
                "score_method": SCORE_METHOD_RELATED,
                "score_label": "internally_calculated_relatedness",
                "shared_source_pages": sorted(_page_ids(target) & _page_ids(candidate)),
            }
        )
    related.sort(key=lambda item: (-item["relatedness_score"], item.get("normalized_keyword") or ""))
    return related[:limit]


async def related_keywords(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    target = kwargs.get("keyword") or {}
    candidates = list(kwargs.get("candidates") or [])
    related = find_related_keywords(target, candidates, limit=int(kwargs.get("limit") or 20))
    return {"count": len(related), "related": related}
