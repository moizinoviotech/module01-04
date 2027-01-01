"""Fetch licensed Ahrefs DR/UR and backlink rows. Does not invent scores."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.ahrefs.client import (
    AHREFS_BACKLINKS_STATS_URL,
    AHREFS_BACKLINKS_URL,
    AHREFS_CONTENT_SEARCH_URL,
    AHREFS_DOMAIN_RATING_FREE_URL,
    AHREFS_REFDOMAINS_URL,
    AHREFS_URL_RATING_URL,
    BACKLINK_SELECT,
    CONTENT_SELECT,
    REFDOMAIN_SELECT,
    AhrefsApiError,
    _limit,
    ahrefs_configured,
    ahrefs_get,
    ahrefs_missing_fields,
    ahrefs_report_date,
    site_explorer_denied,
    parse_backlinks,
    parse_backlinks_stats,
    parse_content_pages,
    parse_domain_rating,
    parse_refdomains,
    parse_url_rating,
)
from modules.module_02_backlinks.dr_ur.ratings import (
    _host_matches,
    normalize_domain,
    normalize_page,
    public_licensed_score,
)
from modules.module_02_backlinks.dr_ur.repository import get_rating_repository
from modules.module_02_backlinks.shared.crawler_links import store_parsed_links

DISCLAIMER = (
    "Domain Rating comes from Ahrefs. Public API keys use the free Domain Rating endpoint. "
    "URL Rating and backlinks need a paid Site Explorer key. Scores are licensed Ahrefs "
    "metrics, not Google metrics, and are not invented here."
)
DR_ATTRIBUTION = "Domain Rating by Ahrefs"
DR_ATTRIBUTION_URL = "https://ahrefs.com/"
DR_LICENSE_URL = "http://ahrefs.com/legal/domain-rating-license"


def _unavailable(message: str) -> dict[str, Any]:
    missing = ahrefs_missing_fields()
    return {
        "status": "unavailable",
        "provider": "ahrefs",
        "items": [],
        "missing": missing,
        "message": message,
        "disclaimer": DISCLAIMER,
    }


async def ahrefs_status() -> dict[str, Any]:
    connected = ahrefs_configured()
    return {
        "provider": "ahrefs",
        "connected": connected,
        "required_env": ["AHREFS_API_KEY"],
        "missing": [] if connected else ahrefs_missing_fields(),
        "status": "connected" if connected else "disconnected",
        "detail": (
            "Ahrefs is configured. Public keys fill Domain Rating only. URL Rating and "
            "backlinks need a paid Site Explorer API key."
            if connected
            else "Add AHREFS_API_KEY in backend/.env. DR/UR stay empty until the key is set."
        ),
        "disclaimer": DISCLAIMER,
    }


async def fetch_domain_rating(target: str) -> dict[str, Any]:
    domain = normalize_domain(target)
    if not domain:
        return _unavailable("Enter a domain, for example hp.com")
    if not ahrefs_configured():
        return _unavailable(
            "Ahrefs API key is missing. Domain Rating stays empty and is not invented."
        )
    try:
        payload = await ahrefs_get(
            AHREFS_DOMAIN_RATING_FREE_URL,
            {"target": domain},
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs Domain Rating is unavailable ({exc}). Values stay empty.")
    parsed = parse_domain_rating(payload)
    return {
        "status": "available" if parsed["domain_rating"] is not None else "unavailable",
        "provider": "ahrefs",
        "source": "ahrefs_public",
        "endpoint": "public/domain-rating-free",
        "target": domain,
        "date": ahrefs_report_date(),
        "domain_rating": parsed["domain_rating"],
        "ahrefs_rank": parsed["ahrefs_rank"],
        "license": parsed.get("license") or DR_LICENSE_URL,
        "attribution": DR_ATTRIBUTION,
        "attribution_url": DR_ATTRIBUTION_URL,
        "message": None if parsed["domain_rating"] is not None else (
            "Ahrefs returned no Domain Rating. The score stays empty and is not invented."
        ),
        "disclaimer": DISCLAIMER,
    }


async def fetch_url_rating(target: str) -> dict[str, Any]:
    page = normalize_page(target)
    if not page:
        return _unavailable("Enter a page URL, for example https://hp.com/laptops")
    if not ahrefs_configured():
        return _unavailable(
            "Ahrefs API key is missing. URL Rating stays empty and is not invented."
        )
    try:
        payload = await ahrefs_get(
            AHREFS_URL_RATING_URL,
            {"target": page, "date": ahrefs_report_date()},
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs URL Rating is unavailable ({exc}). Values stay empty.")
    parsed = parse_url_rating(payload)
    return {
        "status": "available" if parsed["url_rating"] is not None else "unavailable",
        "provider": "ahrefs",
        "target": page,
        "date": ahrefs_report_date(),
        "url_rating": parsed["url_rating"],
        "ahrefs_rank": parsed["ahrefs_rank"],
        "message": None if parsed["url_rating"] is not None else (
            "Ahrefs returned no URL Rating. The score stays empty and is not invented."
        ),
        "disclaimer": DISCLAIMER,
    }


async def fetch_backlinks_stats(target: str, *, mode: str = "subdomains") -> dict[str, Any]:
    domain = normalize_domain(target) or normalize_page(target)
    if not domain:
        return _unavailable("Enter a domain or URL.")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Backlink stats stay empty.")
    try:
        payload = await ahrefs_get(
            AHREFS_BACKLINKS_STATS_URL,
            {"target": domain, "date": ahrefs_report_date(), "mode": mode or "subdomains"},
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs backlink stats are unavailable ({exc}).")
    stats = parse_backlinks_stats(payload)
    return {
        "status": "available",
        "provider": "ahrefs",
        "target": domain,
        "date": ahrefs_report_date(),
        "metrics": stats,
        "disclaimer": DISCLAIMER,
    }


async def fetch_backlinks(target: str, *, limit: int | None = None, mode: str = "subdomains") -> dict[str, Any]:
    domain = normalize_domain(target) or normalize_page(target)
    if not domain:
        return _unavailable("Enter a domain or URL.")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Backlinks stay empty and are not invented.")
    cap = _limit(limit)
    try:
        payload = await ahrefs_get(
            AHREFS_BACKLINKS_URL,
            {
                "target": domain,
                "select": BACKLINK_SELECT,
                "limit": cap,
                "mode": mode or "subdomains",
                "history": "live",
                "aggregation": "1_per_domain",
            },
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs backlinks are unavailable ({exc}). Rows stay empty.")
    rows = parse_backlinks(payload)
    return {
        "status": "available" if rows else "unavailable",
        "provider": "ahrefs",
        "target": domain,
        "items": rows,
        "count": len(rows),
        "message": None if rows else "Ahrefs returned no live backlinks. Rows stay empty and are not invented.",
        "disclaimer": DISCLAIMER,
    }


async def fetch_referring_domains(target: str, *, limit: int | None = None, mode: str = "subdomains") -> dict[str, Any]:
    domain = normalize_domain(target)
    if not domain:
        return _unavailable("Enter a domain, for example hp.com")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Referring domains stay empty.")
    cap = _limit(limit)
    try:
        payload = await ahrefs_get(
            AHREFS_REFDOMAINS_URL,
            {
                "target": domain,
                "select": REFDOMAIN_SELECT,
                "limit": cap,
                "mode": mode or "subdomains",
            },
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs referring domains are unavailable ({exc}).")
    rows = parse_refdomains(payload)
    return {
        "status": "available" if rows else "unavailable",
        "provider": "ahrefs",
        "target": domain,
        "items": rows,
        "count": len(rows),
        "message": None if rows else "Ahrefs returned no referring domains. Rows stay empty.",
        "disclaimer": DISCLAIMER,
    }


async def refresh_ahrefs_ratings(domain: str, url: str | None = None) -> dict[str, Any]:
    """Store licensed Ahrefs DR/UR so DR & UR cards can show measured scores."""
    tracked = normalize_domain(domain or url or "")
    page = normalize_page(url) if url else None
    if not tracked:
        return _unavailable("Enter a domain, for example hp.com")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Licensed DR/UR stay empty.")
    repo = get_rating_repository()
    dr = await fetch_domain_rating(tracked)
    ur = await fetch_url_rating(page) if page and not site_explorer_denied() else None
    saved: dict[str, Any] = {}
    if dr.get("domain_rating") is not None:
        observation = await repo.save_observation(
            target_type="domain",
            target=tracked,
            metric="dr",
            score=float(dr["domain_rating"]),
            status="available",
            provider="ahrefs",
            scale="0-100",
            licensed=True,
            source=str(dr.get("source") or "ahrefs_public"),
            observed_at=f"{dr.get('date')}T00:00:00+00:00",
        )
        saved["domain_rating"] = public_licensed_score(observation, "dr")
    else:
        saved["domain_rating"] = None
    if ur and ur.get("url_rating") is not None and page:
        observation = await repo.save_observation(
            target_type="url",
            target=page,
            metric="ur",
            score=float(ur["url_rating"]),
            status="available",
            provider="ahrefs",
            scale="0-100",
            licensed=True,
            source="ahrefs_api",
            observed_at=f"{ur.get('date')}T00:00:00+00:00",
        )
        saved["url_rating"] = public_licensed_score(observation, "ur")
    else:
        saved["url_rating"] = None
    return {
        "status": "ok" if saved["domain_rating"] or saved["url_rating"] else "unavailable",
        "provider": "ahrefs",
        "target": tracked,
        "url": page,
        "lookup": {"domain_rating": dr, "url_rating": ur},
        "stored": saved,
        "message": None if saved["domain_rating"] or saved["url_rating"] else (
            dr.get("message") or "Ahrefs returned no licensed DR/UR. Cards stay empty."
        ),
        "disclaimer": DISCLAIMER,
    }


async def _store_ahrefs_backlinks(domain: str, items: list[dict[str, Any]]) -> int:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        source = str(item.get("source_url") or "").strip()
        target = str(item.get("target_url") or "").strip()
        if not source or not target:
            continue
        grouped.setdefault(source, []).append(
            {
                "url": target,
                "target_url": target,
                "anchor_text": item.get("anchor_text"),
                "rel": "nofollow" if item.get("nofollow") else None,
                "nofollow": bool(item.get("nofollow")),
                "is_internal": False,
            }
        )
    stored = 0
    for source, links in grouped.items():
        stored += await store_parsed_links(
            source,
            links,
            only_domain=domain,
            limit=50,
            discovery_source="ahrefs_api",
        )
    return stored


async def harvest_ahrefs_profile(domain: str, url: str | None = None) -> dict[str, Any]:
    """Crawl-style harvest: store licensed DR and Ahrefs backlinks in the same link index."""
    tracked = normalize_domain(domain or url or "")
    page = normalize_page(url) if url else None
    if not tracked:
        return _unavailable("Enter a domain, for example hp.com")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Ahrefs backlinks stay empty.")
    ratings = await refresh_ahrefs_ratings(tracked, None)
    backlinks = await fetch_backlinks(tracked, limit=20)
    stored = 0
    if backlinks.get("items"):
        stored = await _store_ahrefs_backlinks(tracked, backlinks["items"])
    refs: dict[str, Any] = {"status": "unavailable", "items": [], "count": 0}
    if not site_explorer_denied():
        refs = await fetch_referring_domains(tracked, limit=20)
        if page:
            ratings = await refresh_ahrefs_ratings(tracked, page)
    if stored:
        message = (
            f"Stored {stored} Ahrefs backlinks in the same inbound index the crawler uses."
        )
    elif backlinks.get("message"):
        message = str(backlinks["message"])
    else:
        message = ratings.get("message")
    ok = bool((ratings.get("stored") or {}).get("domain_rating") or stored)
    return {
        "status": "ok" if ok else "unavailable",
        "provider": "ahrefs",
        "target": tracked,
        "url": page,
        "domain_rating": (ratings.get("lookup") or {}).get("domain_rating"),
        "url_rating": (ratings.get("lookup") or {}).get("url_rating"),
        "stored": ratings.get("stored"),
        "backlinks": backlinks,
        "referring_domains": refs,
        "stored_links": stored,
        "items": backlinks.get("items") or [],
        "count": stored,
        "message": message,
        "disclaimer": DISCLAIMER,
        "attribution": DR_ATTRIBUTION,
        "attribution_url": DR_ATTRIBUTION_URL,
    }


async def fetch_mention_pages(brand: str, domain: str, *, limit: int | None = None) -> dict[str, Any]:
    tracked = normalize_domain(domain)
    name = (brand or "").strip()
    if not tracked or len(name) < 2:
        return _unavailable("Brand and domain are required for Ahrefs mention search.")
    if not ahrefs_configured():
        return _unavailable("Ahrefs API key is missing. Mention pages stay empty.")
    query = f'"{name}" -site:{tracked}'
    cap = _limit(limit)
    try:
        payload = await ahrefs_get(
            AHREFS_CONTENT_SEARCH_URL,
            {"query": query, "select": CONTENT_SELECT, "limit": cap},
        )
    except AhrefsApiError as exc:
        return _unavailable(f"Ahrefs mention search is unavailable ({exc}). Pages stay empty.")
    rows = [
        item
        for item in parse_content_pages(payload)
        if item.get("url") and not _host_matches(str(item["url"]), tracked)
    ]
    return {
        "status": "available" if rows else "unavailable",
        "provider": "ahrefs",
        "query": query,
        "items": rows,
        "candidates": [str(item["url"]) for item in rows],
        "count": len(rows),
        "message": None if rows else (
            "Ahrefs Content Explorer returned no mention pages. Rows stay empty and are not invented."
        ),
        "disclaimer": DISCLAIMER,
    }


async def harvest_ahrefs_mentions(
    brand: str,
    domain: str,
    competitors: list[str] | None = None,
    *,
    limit: int | None = None,
) -> dict[str, Any]:
    """Find Ahrefs mention pages and competitor backlinks. Does not invent unlinked rows."""
    tracked = normalize_domain(domain)
    mentions = await fetch_mention_pages(brand, tracked, limit=limit)
    stored = 0
    competitor_rows: list[dict[str, Any]] = []
    if not site_explorer_denied():
        seen: set[str] = set()
        for raw in competitors or []:
            competitor = normalize_domain(raw)
            if not competitor or competitor == tracked or competitor in seen:
                continue
            seen.add(competitor)
            backlinks = await fetch_backlinks(competitor, limit=limit)
            count = 0
            if backlinks.get("items"):
                count = await _store_ahrefs_backlinks(competitor, backlinks["items"])
                stored += count
            competitor_rows.append(
                {
                    "competitor": competitor,
                    "status": backlinks.get("status"),
                    "stored_links": count,
                    "message": backlinks.get("message"),
                }
            )
            if len(seen) >= 2:
                break
    return {
        "status": mentions.get("status") or "unavailable",
        "provider": "ahrefs",
        "query": mentions.get("query"),
        "items": mentions.get("items") or [],
        "candidates": mentions.get("candidates") or [],
        "count": mentions.get("count") or 0,
        "stored_competitor_links": stored,
        "competitors": competitor_rows,
        "message": mentions.get("message"),
        "disclaimer": DISCLAIMER,
    }
