"""Personal Keyword Difficulty calculations."""
from __future__ import annotations

from typing import Any

from modules.module_01_keyword_research.keywords_explorer.crawler_integration.data_processor import page_search_blob
from modules.module_01_keyword_research.keywords_explorer.keyword_difficulty import (
    _referring_domains,
    calculate_difficulty,
    index_links_by_target,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    content_tokens,
    domain_matches,
    phrase_matches,
    url_matches_domain,
)


def _page_relevance(keyword: str, page: dict[str, Any]) -> float:
    headings = " ".join(item for values in (page.get("headings") or {}).values() for item in values)
    if phrase_matches(keyword, page.get("title")):
        return 100.0
    if phrase_matches(keyword, headings):
        return 75.0
    if phrase_matches(keyword, page.get("body_text")):
        return 40.0
    tokens = set(content_tokens(keyword))
    if tokens and tokens <= set(content_tokens(page_search_blob(page))):
        return 30.0
    return 0.0


def calculate_personal_kd(
    domain: str,
    keyword: str,
    pages: list[dict[str, Any]],
    links: list[dict[str, Any]],
    ranking_position: int | None = None,
) -> dict[str, Any]:
    """Personalized difficulty using domain-specific signals. Not a renamed general KD."""
    domain_pages = [
        page
        for page in pages
        if domain_matches(page.get("hostname"), domain) or url_matches_domain(page.get("url"), domain)
    ]
    general = calculate_difficulty(keyword, pages, links)
    relevances = [_page_relevance(keyword, page) for page in domain_pages]
    content_relevance = max(relevances) if relevances else 0.0
    title_heading = max(
        (
            100.0
            if phrase_matches(keyword, page.get("title"))
            else 70.0
            if phrase_matches(
                keyword,
                " ".join(item for values in (page.get("headings") or {}).values() for item in values),
            )
            else 0.0
        )
        for page in domain_pages
    ) if domain_pages else 0.0
    keyword_tokens = content_tokens(keyword)
    corpus_tokens = set(content_tokens(" ".join(page_search_blob(page) for page in domain_pages)))
    if domain_pages and keyword_tokens:
        topical = round((sum(1 for token in keyword_tokens if token in corpus_tokens) / len(keyword_tokens)) * 100.0, 2)
    else:
        topical = 0.0
    internal_links = [
        link
        for link in links
        if url_matches_domain(link.get("source_url"), domain)
        and url_matches_domain(link.get("target_url"), domain)
    ]
    internal_strength = min(100.0, len(internal_links) * 8.0) if domain_pages else None
    domain_urls = {str(page.get("url") or "") for page in domain_pages if page.get("url")}
    referring_score, referring_meta = _referring_domains(
        domain_urls,
        links,
        index_links_by_target(links),
    )
    backlink_strength = referring_score if referring_meta.get("status") == "measured" else None
    ranking_strength = None if ranking_position is None else max(0.0, 100.0 - ((ranking_position - 1) * 4.0))

    factors = {
        "general_kd": {
            "value": general["difficulty"],
            "status": "internal_estimate" if general["difficulty"] is not None else "unavailable",
            "method": general["difficulty_method"],
        },
        "topical_relevance": {"value": topical, "status": "measured" if domain_pages else "unavailable"},
        "content_relevance": {"value": content_relevance, "status": "measured" if domain_pages else "unavailable"},
        "title_heading_relevance": {"value": title_heading, "status": "measured" if domain_pages else "unavailable"},
        "internal_linking": {
            "value": internal_strength,
            "status": "measured" if internal_strength is not None else "unavailable",
        },
        "backlink_strength": {
            "value": backlink_strength,
            "status": "measured" if backlink_strength is not None else "unavailable",
        },
        "ranking_strength": {
            "value": ranking_strength,
            "status": "measured" if ranking_strength is not None else "unavailable",
        },
    }
    missing = [name for name, payload in factors.items() if payload["status"] == "unavailable"]
    ease = 0.0
    weights = {
        "topical_relevance": 0.20,
        "content_relevance": 0.25,
        "title_heading_relevance": 0.15,
        "internal_linking": 0.10,
        "backlink_strength": 0.15,
        "ranking_strength": 0.15,
    }
    usable = {name: weights[name] for name in weights if factors[name]["status"] != "unavailable"}
    total_weight = sum(usable.values()) or 1.0
    for name, weight in usable.items():
        ease += (weight / total_weight) * float(factors[name]["value"] or 0)
    if general["difficulty"] is None:
        personal = None
        recommendation = (
            "General keyword difficulty is unavailable because indexed crawler signals are missing."
        )
    else:
        personal = round(min(100.0, max(0.0, general["difficulty"] - (ease * 0.45))), 2)
        if personal < general["difficulty"]:
            recommendation = (
                "This keyword looks easier for the selected domain than the general market estimate "
                "because the site already shows topical or on-page relevance."
            )
        else:
            recommendation = (
                "This keyword looks as hard or harder for the selected domain because site-specific "
                "relevance or authority signals are weak or unavailable."
            )
    if not domain_pages:
        recommendation = "No indexed pages were found for this domain, so personalization is limited."
    authority_keys = ("topical_relevance", "content_relevance", "title_heading_relevance", "internal_linking", "backlink_strength")
    authority_scores = [float(factors[key]["value"] or 0) for key in authority_keys if factors[key]["status"] == "measured"]
    topical_authority = round(sum(authority_scores) / len(authority_scores), 2) if authority_scores else None
    site_inputs = {
        "indexed_domain_pages": len(domain_pages),
        "keyword_tokens": len(keyword_tokens),
        "matched_keyword_tokens": sum(1 for token in keyword_tokens if token in corpus_tokens),
        "internal_links": len(internal_links),
        "referring_domains": (referring_meta or {}).get("referring_domains"),
        "latest_rank_position": ranking_position,
        "ranking_strength": factors["ranking_strength"]["value"],
        "topical_authority": topical_authority,
    }
    return {
        "domain": domain,
        "keyword": keyword,
        "general_kd": general["difficulty"],
        "personal_kd": personal,
        "topical_authority": {
            "score": topical_authority,
            "status": "measured" if topical_authority is not None else "unavailable",
            "inputs": {key: factors[key] for key in authority_keys},
            "method": "internal_topical_authority_v1",
            "disclaimer": "Internal topical/authority summary from crawler page and link signals, not a third-party Domain Rating.",
        },
        "site_inputs": site_inputs,
        "factors": factors,
        "missing_signals": missing,
        "recommendation": recommendation,
        "method": "personal_kd_v1",
        "disclaimer": (
            "Personal KD is an internal domain-specific estimate. It is not official Ahrefs KD "
            "and it is not a renamed copy of general KD."
        ),
        "general_kd_detail": general,
    }


