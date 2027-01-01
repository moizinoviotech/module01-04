"""Generate internally scored keyword suggestions from indexed crawler data."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import SCORE_METHOD_SUGGESTIONS
from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import discover_keywords_from_pages
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    content_tokens,
    distinctive_seed_tokens,
    distinctive_token_overlap,
    expand_seed_tokens,
    jaccard,
    normalize_keyword,
    phrase_matches,
    seed_keyword_matches,
    seed_token_overlap,
    sequence_similarity,
    token_variants,
    tokenize,
)


def _is_seed_variant(seed: str, candidate: str) -> bool:
    seed_tokens = tokenize(seed)
    candidate_tokens = tokenize(candidate)
    if not seed_tokens or len(seed_tokens) != len(candidate_tokens):
        return False
    return all(token_variants(left) & token_variants(right) for left, right in zip(seed_tokens, candidate_tokens))


def suggestion_relevance(
    seed: str,
    candidate: str,
    *,
    seed_pages: set[str],
    candidate_pages: set[str],
    term_frequency: int,
    max_frequency: int,
) -> float:
    """Return an internally calculated relevance score from 0 to 100."""
    seed_tokens = distinctive_seed_tokens(seed) or content_tokens(seed) or tokenize(seed)
    candidate_tokens = content_tokens(candidate) or tokenize(candidate)
    overlap = jaccard(seed_tokens, candidate_tokens)
    text_score = sequence_similarity(normalize_keyword(seed), normalize_keyword(candidate))
    page_overlap = 0.0
    if seed_pages or candidate_pages:
        union = seed_pages | candidate_pages
        page_overlap = len(seed_pages & candidate_pages) / len(union) if union else 0.0
    tf_score = (term_frequency / max_frequency) if max_frequency else 0.0
    contains_seed = 1.0 if normalize_keyword(seed) in normalize_keyword(candidate) else 0.0
    score = (
        0.30 * overlap
        + 0.20 * text_score
        + 0.25 * page_overlap
        + 0.15 * tf_score
        + 0.10 * contains_seed
    )
    return round(min(100.0, max(0.0, score * 100.0)), 2)


def generate_suggestions(
    seed: str,
    pages: list[dict[str, Any]],
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Generate suggestions from phrase extraction, n-grams, TF, and co-occurrence."""
    normalized_seed = normalize_keyword(seed)
    if not normalized_seed:
        return []
    extracted = discover_keywords_from_pages(pages)
    vocabulary: set[str] = set()
    page_tokens: dict[str, set[str]] = {}
    for page in pages:
        blob_tokens = page.get("search_blob_tokens")
        if blob_tokens is None:
            blob_tokens = set(
                tokenize(
                    " ".join(
                        [
                            page.get("title") or "",
                            page.get("meta_description") or "",
                            page.get("body_text") or "",
                            " ".join(
                                item
                                for values in (page.get("headings") or {}).values()
                                for item in values
                            ),
                        ]
                    )
                )
            )
        token_set = set(blob_tokens)
        page_tokens[str(page.get("page_id"))] = token_set
        vocabulary.update(token_set)
    seed_tokens = set(expand_seed_tokens(normalized_seed, vocabulary) or tokenize(normalized_seed))
    seed_variant_tokens = set(seed_tokens)
    for token in seed_tokens:
        seed_variant_tokens.update(token_variants(token))
    needed = distinctive_seed_tokens(normalized_seed, vocabulary)
    min_overlap = 1 if len(needed) <= 1 else min(2, len(needed))
    seed_pages = set()
    for page in pages:
        if not seed_tokens:
            break
        blob_tokens = page_tokens.get(str(page.get("page_id"))) or set()
        if seed_token_overlap(normalized_seed, blob_tokens, seed_vocabulary=vocabulary):
            seed_pages.add(page.get("page_id"))
    max_frequency = max((int(item.get("occurrence_count") or 1) for item in extracted), default=1)
    cooccurrence: dict[str, set[str]] = defaultdict(set)
    for item in extracted:
        for page_id in item.get("page_ids") or []:
            cooccurrence[item["normalized_keyword"]].add(page_id)

    suggestions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in extracted:
        candidate = item["normalized_keyword"]
        if not candidate or candidate == normalized_seed or candidate in seen:
            continue
        seen.add(candidate)
        candidate_pages = set(item.get("page_ids") or cooccurrence.get(candidate) or [])
        candidate_tokens = set(tokenize(candidate))
        if not (
            seed_variant_tokens & candidate_tokens
            or normalized_seed in candidate
            or _is_seed_variant(normalized_seed, candidate)
        ):
            continue
        distinctive_overlap = distinctive_token_overlap(
            normalized_seed,
            candidate_tokens,
            seed_vocabulary=vocabulary,
        )
        related_to_seed = (
            seed_keyword_matches(normalized_seed, candidate, vocabulary)
            or phrase_matches(normalized_seed, candidate)
            or distinctive_overlap >= min_overlap
            or _is_seed_variant(normalized_seed, candidate)
        )
        if not related_to_seed:
            continue
        score = suggestion_relevance(
            normalized_seed,
            candidate,
            seed_pages=set(seed_pages),
            candidate_pages=candidate_pages,
            term_frequency=int(item.get("occurrence_count") or 1),
            max_frequency=max_frequency,
        )
        if score <= 0:
            continue
        suggestions.append(
            {
                "keyword": item.get("keyword") or candidate,
                "normalized_keyword": candidate,
                "relevance_score": score,
                "score_method": SCORE_METHOD_SUGGESTIONS,
                "score_label": "internally_calculated_relevance",
                "source_pages": item.get("source_pages") or [],
                "occurrence_count": item.get("occurrence_count"),
            }
        )
    suggestions.sort(key=lambda row: (-row["relevance_score"], row["normalized_keyword"]))
    return suggestions[:limit]


async def keyword_suggestions(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    seed = str(kwargs.get("keyword") or kwargs.get("seed") or "")
    pages = list(kwargs.get("pages") or [])
    limit = int(kwargs.get("limit") or 50)
    suggestions = generate_suggestions(seed, pages, limit=limit)
    return {
        "seed": seed,
        "count": len(suggestions),
        "suggestions": suggestions,
        "disclaimer": "Suggestions are generated from indexed crawler content, not Google autocomplete.",
    }
