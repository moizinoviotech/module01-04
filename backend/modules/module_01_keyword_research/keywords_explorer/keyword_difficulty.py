"""Internal keyword difficulty estimation from available crawler signals.

This is not official Ahrefs Keyword Difficulty.

Formula (internal_kd_v1)
----------------------
Available signals are scored from 0 to 100:

* page_competition = min(100, competing_indexed_pages * 12)
* content_strength = average page relevance for competing pages
  (title/H1 exact match = 100, heading/meta match = 70, body match = 40)
* referring_domains = min(100, unique_referring_hosts * 10) when link data exists
* inlinks = min(100, average_inlink_count * 8) when URL inlink counts exist

Missing signals are omitted. Remaining weights are renormalized:

    KD = sum(weight_i * score_i) / sum(weight_i for available signals)

Default weights: page_competition 0.40, content_strength 0.25,
referring_domains 0.20, inlinks 0.15.

Search volume, CPC, and Google SERP competition are never invented.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from modules.module_01_keyword_research.keywords_explorer.constants import DIFFICULTY_WEIGHTS, SCORE_METHOD_DIFFICULTY
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.data_processor import page_search_blob
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    normalize_keyword,
    phrase_matches,
    token_matches_vocabulary,
    tokenize,
)


def _page_relevance(keyword: str, page: dict[str, Any]) -> float:
    needle = normalize_keyword(keyword)
    title = page.get("_norm_title")
    if title is None:
        title = normalize_keyword(page.get("title"))
    h1 = page.get("_norm_h1")
    if h1 is None:
        h1 = normalize_keyword(" ".join((page.get("headings") or {}).get("h1") or []))
    headings = page.get("_norm_headings")
    if headings is None:
        headings = normalize_keyword(
            " ".join(
                item
                for values in (page.get("headings") or {}).values()
                for item in values
            )
        )
    meta = page.get("_norm_meta")
    if meta is None:
        meta = normalize_keyword(page.get("meta_description"))
    body = page.get("_norm_body")
    if body is None:
        body = normalize_keyword(page.get("body_text"))
    if needle and (phrase_matches(needle, title) or phrase_matches(needle, h1)):
        return 100.0
    if needle and (phrase_matches(needle, headings) or phrase_matches(needle, meta)):
        return 70.0
    if needle and phrase_matches(needle, body):
        return 40.0
    tokens = tokenize(needle)
    blob_tokens = page.get("search_blob_tokens")
    if blob_tokens is None:
        blob_tokens = set(tokenize(page.get("search_blob") or page_search_blob(page)))
    if tokens and all(token_matches_vocabulary(token, blob_tokens) for token in tokens):
        return 35.0
    return 0.0


def index_links_by_target(links: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]] | None:
    """Group crawler links by target URL for repeated difficulty lookups."""
    if links is None:
        return None
    indexed: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for link in links:
        indexed[str(link.get("target_url") or "")].append(link)
    return indexed


def _referring_domains(
    competing_urls: set[str],
    links: list[dict[str, Any]] | None,
    links_by_target: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[float | None, dict[str, Any]]:
    if links is None:
        return None, {"status": "unavailable", "reason": "link_data_not_loaded"}
    if not links:
        return None, {"status": "unavailable", "reason": "no_crawler_link_records"}
    hosts: set[str] = set()
    matched = 0
    grouped = links_by_target if links_by_target is not None else index_links_by_target(links) or {}
    for url in competing_urls:
        for link in grouped.get(url, []):
            matched += 1
            source = str(link.get("source_url") or "")
            host = urlparse(source).hostname
            if host:
                hosts.add(host.lower())
    if matched == 0:
        return 0.0, {
            "status": "measured",
            "referring_domains": 0,
            "matched_links": 0,
        }
    score = min(100.0, len(hosts) * 10.0)
    return score, {
        "status": "measured",
        "referring_domains": len(hosts),
        "matched_links": matched,
    }


def calculate_difficulty(
    keyword: str,
    pages: list[dict[str, Any]],
    links: list[dict[str, Any]] | None = None,
    weights: dict[str, float] | None = None,
    links_by_target: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Estimate difficulty from 0 to 100 using available crawler signals."""
    needle = normalize_keyword(keyword)
    if not pages:
        missing = ["page_competition", "content_strength", "referring_domains", "inlinks"]
        return {
            "keyword": keyword,
            "difficulty": None,
            "difficulty_status": "unavailable",
            "difficulty_method": SCORE_METHOD_DIFFICULTY,
            "score_label": "internally_estimated_keyword_difficulty",
            "disclaimer": "Internal estimate from indexed crawler signals. This is not official Ahrefs KD.",
            "signals": {
                name: {"status": "unavailable", "reason": "no_indexed_crawler_pages"}
                for name in missing
            },
            "missing_signals": missing,
            "weights_used": {},
            "search_volume": None,
            "cpc": None,
            "volume_status": "unavailable",
            "cpc_status": "unavailable",
            "calculated_at": datetime.now(timezone.utc).isoformat(),
        }
    competing = []
    for page in pages:
        relevance = _page_relevance(needle, page)
        if relevance > 0:
            competing.append((page, relevance))

    if not competing:
        missing = ["content_strength", "referring_domains", "inlinks"]
        return {
            "keyword": keyword,
            "difficulty": None,
            "difficulty_status": "unavailable",
            "difficulty_method": SCORE_METHOD_DIFFICULTY,
            "score_label": "internally_estimated_keyword_difficulty",
            "disclaimer": "Internal estimate from indexed crawler signals. This is not official Ahrefs KD.",
            "signals": {
                "page_competition": {
                    "status": "measured",
                    "competing_pages": 0,
                    "score": 0.0,
                },
                "content_strength": {"status": "unavailable", "reason": "no_competing_indexed_pages"},
                "referring_domains": {"status": "unavailable", "reason": "no_competing_indexed_pages"},
                "inlinks": {"status": "unavailable", "reason": "no_competing_indexed_pages"},
            },
            "missing_signals": missing,
            "weights_used": {},
            "search_volume": None,
            "cpc": None,
            "volume_status": "unavailable",
            "cpc_status": "unavailable",
            "calculated_at": datetime.now(timezone.utc).isoformat(),
        }

    signals: dict[str, Any] = {}
    scores: dict[str, float] = {}

    page_count = len(competing)
    scores["page_competition"] = min(100.0, page_count * 12.0)
    signals["page_competition"] = {
        "status": "measured",
        "competing_pages": page_count,
        "score": scores["page_competition"],
    }

    if competing:
        content_score = sum(item[1] for item in competing) / len(competing)
        scores["content_strength"] = round(content_score, 2)
        signals["content_strength"] = {
            "status": "measured",
            "average_relevance": scores["content_strength"],
            "score": scores["content_strength"],
        }
    else:
        signals["content_strength"] = {
            "status": "unavailable",
            "reason": "no_competing_indexed_pages",
        }

    competing_urls = {str(page.get("url") or "") for page, _ in competing if page.get("url")}
    referring_score, referring_meta = _referring_domains(competing_urls, links, links_by_target)
    signals["referring_domains"] = referring_meta
    if referring_score is not None:
        scores["referring_domains"] = referring_score
        referring_meta["score"] = referring_score

    inlink_values = [
        page.get("inlink_count")
        for page, _ in competing
        if page.get("inlink_count") is not None
    ]
    if inlink_values:
        average_inlinks = sum(float(value) for value in inlink_values) / len(inlink_values)
        scores["inlinks"] = min(100.0, average_inlinks * 8.0)
        signals["inlinks"] = {
            "status": "measured",
            "average_inlink_count": round(average_inlinks, 2),
            "score": scores["inlinks"],
        }
    else:
        signals["inlinks"] = {
            "status": "unavailable",
            "reason": "inlink_counts_missing",
        }

    active_weights = weights or DIFFICULTY_WEIGHTS
    usable = {
        name: active_weights[name]
        for name in scores
        if name in active_weights
    }
    weight_total = sum(usable.values()) or 1.0
    difficulty = 0.0
    for name, weight in usable.items():
        difficulty += (weight / weight_total) * scores[name]
    difficulty = round(min(100.0, max(0.0, difficulty)), 2)

    missing = [name for name, meta in signals.items() if meta.get("status") == "unavailable"]
    return {
        "keyword": keyword,
        "difficulty": difficulty,
        "difficulty_status": "estimated",
        "difficulty_method": SCORE_METHOD_DIFFICULTY,
        "score_label": "internally_estimated_keyword_difficulty",
        "disclaimer": "Internal estimate from indexed crawler signals. This is not official Ahrefs KD.",
        "signals": signals,
        "missing_signals": missing,
        "weights_used": {name: round(weight / weight_total, 4) for name, weight in usable.items()},
        "search_volume": None,
        "cpc": None,
        "volume_status": "unavailable",
        "cpc_status": "unavailable",
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


async def keyword_difficulty(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    return calculate_difficulty(
        str(kwargs.get("keyword") or ""),
        list(kwargs.get("pages") or []),
        kwargs.get("links"),
        kwargs.get("weights"),
    )
