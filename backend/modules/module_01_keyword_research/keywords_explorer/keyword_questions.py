"""Keyword Questions logic for the Keywords Explorer feature."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import MAX_PHRASE_WORDS
from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import GENERIC_UNIGRAMS
from modules.module_01_keyword_research.keywords_explorer.keyword_suggestions import generate_suggestions
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    STOP_WORDS,
    distinctive_seed_tokens,
    distinctive_token_overlap,
    normalize_keyword,
    phrase_matches,
    seed_keyword_matches,
    tokenize,
)

QUESTION_STARTS = {"how", "what", "why", "when", "where", "who"}


def extract_question_phrases(
    pages: list[dict[str, Any]],
    *,
    seed: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Extract question-like phrases from matched crawler page content."""
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    normalized_seed = normalize_keyword(seed) if seed else ""
    needed = distinctive_seed_tokens(normalized_seed) if normalized_seed else []
    min_overlap = 1 if len(needed) <= 1 else min(2, len(needed) or 1)
    for page in pages:
        texts = [
            page.get("title") or "",
            page.get("meta_description") or "",
            page.get("body_text") or "",
        ]
        for values in (page.get("headings") or {}).values():
            texts.extend(str(item) for item in values or [])
        for text in texts:
            tokens = tokenize(text)
            for index, token in enumerate(tokens):
                if token not in QUESTION_STARTS:
                    continue
                max_n = min(MAX_PHRASE_WORDS, len(tokens) - index)
                for size in range(3, max_n + 1):
                    gram = tokens[index : index + size]
                    if gram[-1] in STOP_WORDS:
                        continue
                    if all(item in STOP_WORDS or item in GENERIC_UNIGRAMS for item in gram[1:]):
                        continue
                    phrase = " ".join(gram)
                    key = normalize_keyword(phrase)
                    if not key or key in seen:
                        continue
                    if normalized_seed:
                        overlap = distinctive_token_overlap(normalized_seed, set(gram))
                        if not (
                            seed_keyword_matches(normalized_seed, key)
                            or phrase_matches(normalized_seed, key)
                            or overlap >= min_overlap
                        ):
                            continue
                    seen.add(key)
                    found.append(
                        {
                            "keyword": phrase,
                            "normalized_keyword": key,
                            "relevance_score": 40.0,
                            "score_method": "internal_question_extract_v1",
                            "score_label": "internally_calculated_relevance",
                            "source_pages": [
                                {
                                    "page_id": page.get("page_id"),
                                    "url_id": page.get("url_id"),
                                    "domain_id": page.get("domain_id"),
                                    "url": page.get("url"),
                                    "source_field": "question",
                                    "occurrence_count": 1,
                                    "weight": 1,
                                }
                            ],
                            "occurrence_count": 1,
                            "source_kind": "crawler_extracted",
                        }
                    )
                    if len(found) >= limit:
                        return found
    return found


async def keyword_questions(**kwargs: Any) -> dict[str, Any]:
    """Return question-style suggestions extracted from indexed content."""
    seed = str(kwargs.get("keyword") or kwargs.get("seed") or "")
    pages = list(kwargs.get("pages") or [])
    extracted = extract_question_phrases(pages, seed=seed, limit=int(kwargs.get("limit") or 50))
    suggestions = [
        item
        for item in generate_suggestions(seed, pages, limit=int(kwargs.get("limit") or 50))
        if str(item.get("normalized_keyword") or "").split(" ")[0] in QUESTION_STARTS
    ]
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in [*extracted, *suggestions]:
        key = str(item.get("normalized_keyword") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(item)
    return {
        "seed": seed,
        "count": len(merged),
        "questions": merged,
        "disclaimer": "Question phrases are extracted from indexed crawler content.",
    }
