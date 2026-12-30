"""Extract, normalize, and deduplicate keywords from crawled page content."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import (
    MAX_NGRAM,
    MAX_PHRASE_WORDS,
    MIN_UNIGRAM_LENGTH,
    SCORE_METHOD_EXTRACT,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import STOP_WORDS, normalize_keyword, tokenize

GENERIC_UNIGRAMS = {
    "home", "more", "all", "any", "new", "best", "support", "download",
    "information", "choose", "learn", "free", "full", "made", "shop", "when",
    "what", "where", "who", "why", "how", "use", "high", "links", "every",
    "public", "time", "live", "featured", "latest", "built", "contained",
    "language", "accessories", "click", "here", "read", "view", "page",
    "menu", "search", "login", "next", "previous", "back", "close", "open",
    "get", "see", "now", "also", "like", "just", "only", "other", "such",
    "buy", "store", "watch", "price", "prices", "product", "products",
    "cart", "checkout", "account", "signin", "signup", "privacy", "cookies",
    "copyright", "subscribe", "newsletter", "share", "follow",
}

CTA_EDGE_TOKENS = {
    "buy", "store", "shop", "learn", "click", "here", "read", "view", "get",
    "see", "now", "menu", "login", "every", "more", "all", "any", "also",
    "like", "just", "only", "other", "such", "home", "page", "links", "search",
    "next", "previous", "back", "close", "open", "download", "support",
    "choose", "featured", "latest", "accessories", "cart", "checkout",
    "account", "product", "products", "price", "prices",
}

URL_NOISE_TOKENS = {"www", "http", "https", "html", "htm", "php", "com", "org", "net", "edu", "gov", "io"}

FIELD_WEIGHTS = {
    "title": 4.0,
    "h1": 3.0,
    "h2": 2.5,
    "meta_description": 2.0,
    "h3": 1.5,
    "h4": 1.2,
    "h5": 1.1,
    "h6": 1.0,
    "body": 1.0,
}


def _valid_phrase(tokens: list[str]) -> bool:
    if not tokens:
        return False
    if len(tokens) > MAX_PHRASE_WORDS:
        return False
    if tokens[0] in STOP_WORDS or tokens[-1] in STOP_WORDS:
        return False
    if all(token in STOP_WORDS or token.isdigit() for token in tokens):
        return False
    if any(len(token) > 40 for token in tokens):
        return False
    if any(tokens[index] == tokens[index + 1] for index in range(len(tokens) - 1)):
        return False
    if len(tokens) > 1 and len(set(tokens)) == 1:
        return False
    if any(token in URL_NOISE_TOKENS for token in tokens):
        return False
    if any(len(token) == 1 and not token.isdigit() for token in tokens):
        return False
    if len(tokens) == 1:
        token = tokens[0]
        if token in STOP_WORDS or token.isdigit() or len(token) < MIN_UNIGRAM_LENGTH:
            return False
        if token in GENERIC_UNIGRAMS:
            return False
    else:
        if tokens[0] in CTA_EDGE_TOKENS or tokens[-1] in CTA_EDGE_TOKENS:
            return False
        if all(token in STOP_WORDS or token in GENERIC_UNIGRAMS or token.isdigit() for token in tokens):
            return False
    return True


def ngrams(tokens: list[str], max_n: int = MAX_NGRAM) -> list[list[str]]:
    """Generate contiguous n-grams from a token list."""
    phrases: list[list[str]] = []
    length = len(tokens)
    for n in range(1, max_n + 1):
        for index in range(0, length - n + 1):
            gram = tokens[index : index + n]
            if _valid_phrase(gram):
                phrases.append(gram)
    return phrases


def extract_from_text(text: str, field: str) -> list[dict[str, Any]]:
    """Extract weighted n-grams from a single text field."""
    tokens = tokenize(text)
    found: list[dict[str, Any]] = []
    weight = FIELD_WEIGHTS.get(field, 1.0)
    for gram in ngrams(tokens):
        phrase = " ".join(gram)
        found.append(
            {
                "keyword": phrase,
                "normalized_keyword": normalize_keyword(phrase),
                "source_field": field,
                "weight": weight,
                "occurrence_count": 1,
            }
        )
    return found


def extract_from_page(page: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract keywords from titles, meta descriptions, headings, and body text."""
    cached = page.get("_extracted_keywords")
    if isinstance(cached, list):
        return cached
    extracted: list[dict[str, Any]] = []
    extracted.extend(extract_from_text(page.get("title") or "", "title"))
    extracted.extend(extract_from_text(page.get("meta_description") or "", "meta_description"))
    headings = page.get("headings") or {}
    for level in range(1, 7):
        field = f"h{level}"
        for heading in headings.get(field) or []:
            extracted.extend(extract_from_text(str(heading), field))
    body_tokens = page.get("body_tokens")
    body_text = " ".join(body_tokens) if body_tokens else (page.get("body_text") or "")
    extracted.extend(extract_from_text(body_text, "body"))
    page["_extracted_keywords"] = extracted
    return extracted


def deduplicate_keywords(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge duplicate normalized keywords and keep the strongest display form."""
    merged: dict[str, dict[str, Any]] = {}
    for item in items:
        key = item.get("normalized_keyword") or normalize_keyword(item.get("keyword"))
        if not key:
            continue
        current = merged.get(key)
        if current is None:
            merged[key] = {
                "keyword": item.get("keyword") or key,
                "normalized_keyword": key,
                "score": float(item.get("weight") or 0) * int(item.get("occurrence_count") or 1),
                "occurrence_count": int(item.get("occurrence_count") or 1),
                "source_fields": {item.get("source_field")} if item.get("source_field") else set(),
                "page_ids": {item.get("page_id")} if item.get("page_id") else set(),
                "sources": [item] if item.get("page_id") or item.get("url") else [],
            }
            continue
        current["occurrence_count"] += int(item.get("occurrence_count") or 1)
        current["score"] += float(item.get("weight") or 0) * int(item.get("occurrence_count") or 1)
        if item.get("source_field"):
            current["source_fields"].add(item.get("source_field"))
        if item.get("page_id"):
            current["page_ids"].add(item.get("page_id"))
        if item.get("page_id") or item.get("url"):
            current["sources"].append(item)
        if len(str(item.get("keyword") or "")) > len(str(current.get("keyword") or "")):
            current["keyword"] = item.get("keyword")
    results = []
    for value in merged.values():
        value["source_fields"] = sorted(field for field in value["source_fields"] if field)
        value["page_ids"] = sorted(page_id for page_id in value["page_ids"] if page_id)
        results.append(value)
    results.sort(key=lambda item: (-item["score"], item["normalized_keyword"]))
    return results


def discover_keywords_from_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract and deduplicate keywords across a set of crawled pages."""
    raw: list[dict[str, Any]] = []
    for page in pages:
        for item in extract_from_page(page):
            raw.append(
                {
                    **item,
                    "page_id": page.get("page_id"),
                    "url_id": page.get("url_id"),
                    "domain_id": page.get("domain_id"),
                    "url": page.get("url"),
                }
            )
    deduped = deduplicate_keywords(raw)
    page_count = max(len(pages), 1)
    for item in deduped:
        item["method"] = SCORE_METHOD_EXTRACT
        item["source_pages"] = _unique_sources(item.get("sources") or [])
        item.pop("sources", None)
        tokens = str(item.get("normalized_keyword") or "").split()
        fields = set(item.get("source_fields") or [])
        coverage = len(item.get("page_ids") or []) / page_count
        if len(tokens) == 1 and coverage >= 0.5:
            item["score"] = float(item.get("score") or 0) * 0.25
        if fields & {"title", "h1"}:
            item["score"] = float(item.get("score") or 0) * 1.5
        elif fields & {"h2", "meta_description"}:
            item["score"] = float(item.get("score") or 0) * 1.2
    deduped.sort(key=lambda item: (-float(item.get("score") or 0), item["normalized_keyword"]))
    return deduped


def _unique_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, Any]] = set()
    unique: list[dict[str, Any]] = []
    counts: dict[tuple[Any, Any], int] = defaultdict(int)
    for source in sources:
        key = (source.get("page_id"), source.get("source_field"))
        counts[key] += int(source.get("occurrence_count") or 1)
        if key in seen:
            continue
        seen.add(key)
        unique.append(
            {
                "page_id": source.get("page_id"),
                "url_id": source.get("url_id"),
                "domain_id": source.get("domain_id"),
                "url": source.get("url"),
                "source_field": source.get("source_field"),
                "weight": source.get("weight"),
            }
        )
    for item in unique:
        item["occurrence_count"] = counts[(item.get("page_id"), item.get("source_field"))]
    return unique
