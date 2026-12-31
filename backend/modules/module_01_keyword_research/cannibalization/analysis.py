"""Cannibalization detection from indexed page overlap."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from math import ceil
from typing import Any
from urllib.parse import urlparse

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
from shared.crawler.url_normalizer import normalize_url

PRIMARY_HEADING_LEVELS = ("h1", "h2")
SECONDARY_HEADING_LEVELS = ("h3", "h4", "h5", "h6")
TOPIC_JACCARD_MIN = 0.5
TITLE_SPLIT_RE = re.compile(r"\s*[|•·]\s*|\s+[-–—:]\s+|,\s+")


class _TitleTemplate:
    def __init__(
        self,
        prefix: list[str],
        suffix: list[str],
        token_suffixes: list[tuple[str, ...]],
        segments: set[str],
    ) -> None:
        self.prefix = prefix
        self.suffix = suffix
        self.token_suffixes = token_suffixes
        self.segments = segments


def canonical_report_domain(domain: str | None) -> str:
    """Store and compare cannibalization domains without a leading www."""
    host = (domain or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def canonical_ranking_url(value: str | None) -> str:
    """Compare ranking URLs across www/non-www hosts and trailing slashes."""
    normalized = normalize_url(str(value or "")) or str(value or "").strip()
    if not normalized:
        return ""
    parsed = urlparse(normalized if "://" in normalized else f"https://{normalized}")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{host}{path}{query}"


def _page_key(page: dict[str, Any]) -> str:
    raw = str(page.get("url") or "")
    return normalize_url(raw) or raw


def _heading_values(page: dict[str, Any], levels: tuple[str, ...] | None = None) -> list[str]:
    headings = page.get("headings") or {}
    selected = levels or tuple(headings)
    values: list[str] = []
    for level in selected:
        for item in headings.get(level) or []:
            text = str(item or "").strip()
            if text:
                values.append(text)
    return values


def _coverage_threshold(page_count: int) -> int:
    if page_count < 3:
        return page_count + 1
    return max(3, ceil(page_count * 0.5))


def _repeated_heading_threshold(page_count: int) -> int:
    if page_count < 3:
        return page_count + 1
    return 3


def _boilerplate_headings(pages: list[dict[str, Any]]) -> set[str]:
    counts: Counter[str] = Counter()
    for page in pages:
        seen = {normalize_keyword(item) for item in _heading_values(page) if normalize_keyword(item)}
        counts.update(seen)
    threshold = _repeated_heading_threshold(len(pages))
    return {heading for heading, count in counts.items() if count >= threshold}


def _shared_title_affixes(pages: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    tokenized = [normalize_keyword(page.get("title")).split() for page in pages if normalize_keyword(page.get("title"))]
    if len(tokenized) < 3:
        return [], []
    threshold = _coverage_threshold(len(tokenized))

    def _shared(from_end: bool) -> list[str]:
        shared: list[str] = []
        limit = min(len(tokens) for tokens in tokenized)
        for size in range(1, limit + 1):
            counts: Counter[tuple[str, ...]] = Counter()
            for tokens in tokenized:
                piece = tuple(tokens[-size:] if from_end else tokens[:size])
                counts[piece] += 1
            best, hits = counts.most_common(1)[0]
            if hits < threshold:
                break
            shared = list(best)
        return shared

    return _shared(False), _shared(True)


def _title_segments(title: str | None) -> list[str]:
    raw = str(title or "").strip()
    if not raw:
        return []
    return [normalize_keyword(part) for part in TITLE_SPLIT_RE.split(raw) if normalize_keyword(part)]


def _repeated_title_segments(pages: list[dict[str, Any]], min_hits: int = 2) -> set[str]:
    counts: Counter[str] = Counter()
    for page in pages:
        segments = _title_segments(page.get("title"))
        if len(segments) < 2:
            continue
        counts[segments[-1]] += 1
        counts[" | ".join(segments[-2:])] += 1
    return {segment for segment, count in counts.items() if count >= min_hits and len(segment.split()) >= 2}


def _repeated_token_suffixes(pages: list[dict[str, Any]], min_hits: int = 3) -> list[tuple[str, ...]]:
    titles = [normalize_keyword(page.get("title")).split() for page in pages if normalize_keyword(page.get("title"))]
    counts: Counter[tuple[str, ...]] = Counter()
    for tokens in titles:
        for size in range(2, len(tokens)):
            counts[tuple(tokens[-size:])] += 1
    suffixes = [suffix for suffix, count in counts.items() if count >= min_hits]
    suffixes.sort(key=len, reverse=True)
    return suffixes


def _title_template(pages: list[dict[str, Any]]) -> _TitleTemplate:
    prefix, suffix = _shared_title_affixes(pages)
    return _TitleTemplate(prefix, suffix, _repeated_token_suffixes(pages), _repeated_title_segments(pages))


def _strip_repeated_segments(title: str | None, repeated_segments: set[str]) -> str:
    segments = _title_segments(title)
    while len(segments) >= 2:
        last = segments[-1]
        last_two = " | ".join(segments[-2:])
        if last in repeated_segments:
            segments = segments[:-1]
            continue
        if last_two in repeated_segments:
            segments = segments[:-2]
            continue
        break
    return " ".join(segments) if segments else normalize_keyword(title)


def _sitewide_title_tokens(pages: list[dict[str, Any]], template: _TitleTemplate) -> set[str]:
    """Treat a title token as chrome only when it appears across different page topics."""
    unique_titles = {
        _distinctive_title(page.get("title"), template)
        for page in pages
        if _distinctive_title(page.get("title"), template)
    }
    counts: Counter[str] = Counter()
    for title in unique_titles:
        counts.update(set(content_tokens(title)))
    threshold = _coverage_threshold(len(pages))
    return {token for token, count in counts.items() if count >= threshold}


def _distinctive_title(title: str | None, template: _TitleTemplate) -> str:
    stripped = _strip_repeated_segments(title, template.segments)
    tokens = normalize_keyword(stripped).split()
    if template.prefix and tokens[: len(template.prefix)] == template.prefix:
        tokens = tokens[len(template.prefix) :]
    if template.suffix and len(tokens) >= len(template.suffix) and tokens[-len(template.suffix) :] == template.suffix:
        tokens = tokens[: -len(template.suffix)]
    for suffix in template.token_suffixes:
        if len(tokens) > len(suffix) and tuple(tokens[-len(suffix) :]) == suffix:
            tokens = tokens[: -len(suffix)]
            break
    distinctive = " ".join(tokens).strip()
    return distinctive or normalize_keyword(title)


def _title_is_copied_site_chrome(title: str | None, pages: list[dict[str, Any]]) -> bool:
    shared = normalize_keyword(title)
    tokens = set(content_tokens(shared))
    if not tokens:
        return True
    other_tokens: set[str] = set()
    for page in pages:
        other = normalize_keyword(page.get("title"))
        if other and other != shared:
            other_tokens.update(content_tokens(other))
    return tokens <= other_tokens


def _h1_text(page: dict[str, Any]) -> str:
    return " ".join(_heading_values(page, ("h1",)))


def _comparable_title(title: str | None, template: _TitleTemplate) -> str:
    return _distinctive_title(title, template)


def _topic_overlap(left: str, right: str, sitewide_tokens: set[str]) -> bool:
    left_norm = normalize_keyword(left)
    right_norm = normalize_keyword(right)
    if left_norm and left_norm == right_norm:
        return True
    left_tokens = content_tokens(left)
    right_tokens = content_tokens(right)
    if not left_tokens or not right_tokens:
        return False
    if min(len(left_tokens), len(right_tokens)) < 2 and left_tokens != right_tokens:
        return False
    shared = set(left_tokens) & set(right_tokens)
    shared_topic = {token for token in shared if token not in sitewide_tokens and len(token) > 2}
    if not shared_topic:
        return False
    return jaccard(left_tokens, right_tokens) >= TOPIC_JACCARD_MIN


def _page_h1_or_title(
    page: dict[str, Any],
    template: _TitleTemplate,
    boilerplate: set[str],
) -> str:
    h1_raw = normalize_keyword(_h1_text(page))
    if h1_raw and h1_raw not in boilerplate:
        return h1_raw
    return _comparable_title(page.get("title"), template)


def _pages_overlap(
    left: dict[str, Any],
    right: dict[str, Any],
    template: _TitleTemplate,
    boilerplate: set[str],
    sitewide_tokens: set[str],
) -> bool:
    left_title = _comparable_title(left.get("title"), template)
    right_title = _comparable_title(right.get("title"), template)
    if _topic_overlap(left_title, right_title, sitewide_tokens):
        return True
    left_title_chrome = _keyword_is_site_chrome(left_title, sitewide_tokens)
    right_title_chrome = _keyword_is_site_chrome(right_title, sitewide_tokens)
    if left_title and right_title and not left_title_chrome and not right_title_chrome:
        return False
    left_h1 = _page_h1_or_title(left, template, boilerplate)
    right_h1 = _page_h1_or_title(right, template, boilerplate)
    return _topic_overlap(left_h1, right_h1, sitewide_tokens)


def _page_topic_similarity(
    left: dict[str, Any],
    right: dict[str, Any],
    template: _TitleTemplate,
    boilerplate: set[str],
    sitewide_tokens: set[str],
) -> float:
    left_title = _comparable_title(left.get("title"), template)
    right_title = _comparable_title(right.get("title"), template)
    left_h1 = _page_h1_or_title(left, template, boilerplate)
    right_h1 = _page_h1_or_title(right, template, boilerplate)
    del sitewide_tokens
    return max(
        sequence_similarity(left_title, right_title),
        sequence_similarity(left_h1, right_h1),
        jaccard(content_tokens(left_title), content_tokens(right_title)),
        jaccard(content_tokens(left_h1), content_tokens(right_h1)),
    )


def phrase_in_primary_fields(
    keyword: str,
    page: dict[str, Any],
    boilerplate: set[str] | None = None,
    template: _TitleTemplate | None = None,
) -> bool:
    title = _comparable_title(page.get("title"), template) if template else normalize_keyword(page.get("title"))
    h1 = _h1_text(page)
    if phrase_matches(keyword, title) or phrase_matches(keyword, h1):
        return True
    tokens = normalize_keyword(keyword).split()
    if len(tokens) < 2:
        return False
    heading_text = " ".join(
        item
        for item in _heading_values(page, PRIMARY_HEADING_LEVELS + SECONDARY_HEADING_LEVELS)
        if normalize_keyword(item) not in (boilerplate or set())
    )
    return phrase_matches(keyword, heading_text)


def _chrome_tokens(
    domain: str,
    prefix: list[str],
    suffix: list[str],
    sitewide_tokens: set[str],
) -> set[str]:
    brand = canonical_report_domain(domain).split(".")[0]
    return set(sitewide_tokens) | set(prefix) | set(suffix) | ({brand} if brand else set())


def _keyword_is_site_chrome(keyword: str, chrome_tokens: set[str]) -> bool:
    tokens = content_tokens(keyword)
    if not tokens:
        return True
    distinctive = [token for token in tokens if token not in chrome_tokens and not token.isdigit()]
    return not distinctive


def _clique_filter(
    pages: list[dict[str, Any]],
    template: _TitleTemplate,
    boilerplate: set[str],
    sitewide_tokens: set[str],
) -> list[dict[str, Any]]:
    remaining = list(pages)
    changed = True
    while changed and len(remaining) >= 2:
        changed = False
        kept = []
        for page in remaining:
            if any(
                other is not page
                and _pages_overlap(page, other, template, boilerplate, sitewide_tokens)
                for other in remaining
            ):
                kept.append(page)
            else:
                changed = True
        remaining = kept
    if len(remaining) < 2:
        return []
    filtered = []
    for page in remaining:
        overlaps = sum(
            1
            for other in remaining
            if other is not page
            and _pages_overlap(page, other, template, boilerplate, sitewide_tokens)
        )
        if overlaps >= max(1, (len(remaining) - 1) // 2):
            filtered.append(page)
    return filtered if len(filtered) >= 2 else remaining


def _collapse_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, ...], dict[str, Any]] = {}
    for case in cases:
        key = tuple(sorted(str(item.get("url") or "") for item in case.get("urls") or []))
        current = grouped.get(key)
        if current is None:
            grouped[key] = case
            continue
        current_tokens = len(str(current.get("keyword") or "").split())
        next_tokens = len(str(case.get("keyword") or "").split())
        if (case.get("similarity") or 0, next_tokens, case.get("keyword") or "") > (
            current.get("similarity") or 0,
            current_tokens,
            current.get("keyword") or "",
        ):
            grouped[key] = case
    collapsed = list(grouped.values())
    collapsed.sort(key=lambda item: (-len(item.get("urls") or []), -item["similarity"], item["keyword"]))
    kept: list[dict[str, Any]] = []
    kept_sets: list[set[str]] = []
    for case in collapsed:
        urls = {str(item.get("url") or "") for item in case.get("urls") or []}
        if any(urls <= existing for existing in kept_sets):
            continue
        kept.append(case)
        kept_sets.append(urls)
    kept.sort(key=lambda item: (-item["similarity"], item["keyword"]))
    return kept


def detect_cannibalization(domain: str, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find potential competing URLs. Shared keywords alone are not enough."""
    domain_pages: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for page in pages:
        if not (domain_matches(page.get("hostname"), domain) or url_matches_domain(page.get("url"), domain)):
            continue
        key = _page_key(page)
        if not key or key in seen_urls:
            continue
        seen_urls.add(key)
        domain_pages.append(page)

    boilerplate = _boilerplate_headings(domain_pages)
    template = _title_template(domain_pages)
    sitewide_tokens = _sitewide_title_tokens(domain_pages, template)
    chrome_tokens = _chrome_tokens(domain, template.prefix, template.suffix, sitewide_tokens)
    sitewide_cutoff = _coverage_threshold(len(domain_pages))

    keyword_pages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    extracted = discover_keywords_from_pages(domain_pages)
    page_by_id = {page.get("page_id"): page for page in domain_pages}
    page_by_url = {_page_key(page): page for page in domain_pages}
    for item in extracted:
        keyword = item.get("normalized_keyword") or ""
        if len(keyword) < 5:
            continue
        for source in item.get("source_pages") or []:
            page = page_by_id.get(source.get("page_id")) or page_by_url.get(
                normalize_url(str(source.get("url") or "")) or str(source.get("url") or "")
            )
            if page:
                keyword_pages[keyword].append(page)

    cases: list[dict[str, Any]] = []
    report_domain = canonical_report_domain(domain)
    for keyword, matched in keyword_pages.items():
        if _keyword_is_site_chrome(keyword, chrome_tokens):
            continue
        unique = {_page_key(page): page for page in matched if _page_key(page)}
        if len(unique) < 2:
            continue
        urls = [
            page
            for page in unique.values()
            if phrase_in_primary_fields(keyword, page, boilerplate, template)
        ]
        if len(urls) < 2:
            continue
        competing_map: dict[str, dict[str, Any]] = {}
        best_similarity = 0.0
        title_overlap = False
        for index, left in enumerate(urls):
            for right in urls[index + 1 :]:
                if not _pages_overlap(left, right, template, boilerplate, chrome_tokens):
                    continue
                title_overlap = True
                similarity = _page_topic_similarity(
                    left, right, template, boilerplate, chrome_tokens
                )
                best_similarity = max(best_similarity, similarity)
                competing_map[_page_key(left)] = left
                competing_map[_page_key(right)] = right
        competing = list(competing_map.values())
        if len(competing) < 2 or not title_overlap:
            continue
        competing = _clique_filter(competing, template, boilerplate, chrome_tokens)
        if len(competing) < 2:
            continue
        identical_titles = len({_comparable_title(page.get("title"), template) for page in competing}) == 1
        if len(normalize_keyword(keyword).split()) < 2 and not identical_titles:
            continue
        if len(competing) >= sitewide_cutoff and not identical_titles:
            continue
        if identical_titles:
            shared_title = _comparable_title(competing[0].get("title"), template)
            raw_title = competing[0].get("title")
            if _title_is_copied_site_chrome(raw_title, domain_pages) or _keyword_is_site_chrome(shared_title, chrome_tokens):
                continue
            if shared_title:
                keyword = shared_title
        severity = "high" if best_similarity >= 0.55 else "medium" if best_similarity >= 0.40 else "low"
        cases.append(
            {
                "domain": report_domain,
                "keyword": keyword,
                "normalized_keyword": normalize_keyword(keyword),
                "similarity": round(best_similarity, 3),
                "severity": severity,
                "evidence": {
                    "reason": "Multiple URLs target the same keyword with overlapping distinctive titles or headings.",
                    "url_count": len(competing),
                    "ranking_data": "unavailable",
                    "ignored_boilerplate_headings": sorted(boilerplate)[:12],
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
    title_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for page in domain_pages:
        title = _comparable_title(page.get("title"), template)
        if title:
            title_groups[title].append(page)
    for title, group in title_groups.items():
        unique = {_page_key(page): page for page in group if _page_key(page)}
        if len(unique) < 2:
            continue
        competing = list(unique.values())
        raw_title = competing[0].get("title")
        if _title_is_copied_site_chrome(raw_title, domain_pages) or _keyword_is_site_chrome(title, chrome_tokens):
            continue
        cases.append(
            {
                "domain": report_domain,
                "keyword": title,
                "normalized_keyword": title,
                "similarity": 1.0,
                "severity": "high",
                "evidence": {
                    "reason": "Multiple URLs share the same distinctive title.",
                    "url_count": len(competing),
                    "ranking_data": "unavailable",
                    "ignored_boilerplate_headings": sorted(boilerplate)[:12],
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
    return _collapse_cases(cases)
