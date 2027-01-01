"""Domain Rating and URL Rating helpers.

Licensed third-party DR/UR stay empty unless a licensed observation exists.
Internal crawler link strength is labeled separately and is not a Google metric.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from shared.crawler.url_normalizer import hostname_of, normalize_url

SCALE = "0-100"
INTERNAL_PROVIDER = "internal_crawler"
INTERNAL_METHOD = "internal_link_strength_v1"
GRAPH_METHOD = "internal_site_graph_v1"


def _cap(limit: int | None, default: int, ceiling: int) -> int:
    return max(1, min(int(limit or default), ceiling))
DISCLAIMER = (
    "Domain Rating scores a domain's backlink profile. URL Rating scores a page's link strength. "
    "They are not Google metrics. Unlicensed third-party DR/UR stay empty."
)


def normalize_domain(value: str | None) -> str:
    raw = (value or "").strip().lower()
    if "://" in raw or raw.startswith("www."):
        host = hostname_of(raw if "://" in raw else f"https://{raw}")
        return (host or raw).removeprefix("www.")
    parsed = urlparse(f"https://{raw}" if raw else "")
    host = (parsed.hostname or raw).lower().rstrip(".")
    return host.removeprefix("www.")


def normalize_page(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    if "://" not in text:
        text = f"https://{text}"
    return normalize_url(text) or text.rstrip("/")


def canonical_metric_page(value: str | None, domain: str | None = None) -> str | None:
    """Homepage or cleaned page URL for UR / page-strength / SERP position."""
    host = normalize_domain(domain or value or "")
    page = normalize_page(value)
    if not page and host:
        page = normalize_page(f"https://{host}/")
    if not page:
        return None
    parsed = urlparse(page)
    if (parsed.path or "/") in {"", "/"}:
        return normalize_page(f"https://{hostname_of(page) or host}/")
    return page


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def empty_licensed_score(metric: str) -> dict[str, Any]:
    return {
        "metric": metric,
        "score": None,
        "status": "unlicensed",
        "provider": None,
        "scale": SCALE,
        "observed_at": None,
        "licensed": False,
        "disclaimer": "Unlicensed scores are withheld.",
    }


def public_licensed_score(observation: dict[str, Any] | None, metric: str) -> dict[str, Any]:
    if not observation or not observation.get("licensed") or observation.get("score") is None:
        payload = empty_licensed_score(metric)
        if observation:
            payload["provider"] = observation.get("provider")
            payload["scale"] = observation.get("scale") or SCALE
            payload["observed_at"] = observation.get("observed_at")
            payload["status"] = "unlicensed"
        return payload
    return {
        "metric": metric,
        "score": float(observation["score"]),
        "status": observation.get("status") or "available",
        "provider": observation.get("provider"),
        "scale": observation.get("scale") or SCALE,
        "observed_at": observation.get("observed_at"),
        "licensed": True,
        "source": observation.get("source"),
    }


def _host_matches(url: str | None, domain: str) -> bool:
    host = hostname_of(str(url or "")) or ""
    if not host or not domain:
        return False
    return host == domain or host.endswith(f".{domain}")


def _score_from_counts(referring_domains: int, inbound_links: int, dofollow: int) -> float:
    raw = (
        40.0 * math.log10(1 + referring_domains)
        + 15.0 * math.log10(1 + inbound_links)
        + 8.0 * math.log10(1 + dofollow)
    )
    return round(min(100.0, raw), 2)


def _link_counts(links: list[dict[str, Any]], *, domain: str | None = None, page: str | None = None) -> dict[str, Any]:
    referring: set[str] = set()
    inbound = 0
    dofollow = 0
    latest = None
    normalized_page = normalize_page(page) if page else None
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if domain:
            if not _host_matches(target, domain) or _host_matches(source, domain):
                continue
        if normalized_page:
            target_norm = normalize_url(target) or target.rstrip("/")
            if target_norm != normalized_page:
                continue
            if hostname_of(source) and hostname_of(target) and hostname_of(source) == hostname_of(target):
                continue
        inbound += 1
        host = hostname_of(source)
        if host:
            referring.add(host)
        if not link.get("nofollow"):
            dofollow += 1
        seen = link.get("last_seen_at") or link.get("first_seen_at")
        if seen and (latest is None or str(seen) > str(latest)):
            latest = seen
    internal_inbound = 0
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if domain and not _host_matches(target, domain):
            continue
        if normalized_page:
            target_norm = normalize_url(target) or target.rstrip("/")
            if target_norm != normalized_page:
                continue
        elif not domain:
            continue
        same_site = _host_matches(source, domain) if domain else (
            bool(hostname_of(source) and hostname_of(target) and hostname_of(source) == hostname_of(target))
        )
        if same_site:
            internal_inbound += 1
    return {
        "referring_domains": len(referring),
        "inbound_links": inbound,
        "dofollow_links": dofollow,
        "internal_inbound_links": internal_inbound,
        "observed_at": latest,
    }


def referring_domain_rows(
    links: list[dict[str, Any]],
    *,
    domain: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Unique external hosts linking into the domain. Crawler corpus only."""
    counts: dict[str, dict[str, Any]] = {}
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(target, domain) or _host_matches(source, domain):
            continue
        host = hostname_of(source)
        if not host:
            continue
        row = counts.setdefault(host, {"referring_domain": host, "inbound_links": 0, "dofollow_links": 0})
        row["inbound_links"] += 1
        if not link.get("nofollow"):
            row["dofollow_links"] += 1
    ranked = sorted(counts.values(), key=lambda item: (-int(item["inbound_links"]), item["referring_domain"]))
    return ranked[: _cap(limit, 25, 50)]


def inbound_link_rows(
    links: list[dict[str, Any]],
    *,
    domain: str,
    page: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """External links pointing at the domain or page from the crawler store."""
    normalized_page = normalize_page(page) if page else None
    rows: list[dict[str, Any]] = []
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(target, domain) or _host_matches(source, domain):
            continue
        if normalized_page:
            target_norm = normalize_url(target) or target.rstrip("/")
            if target_norm != normalized_page:
                continue
        rows.append(
            {
                "source_url": source,
                "source_domain": hostname_of(source),
                "target_url": target,
                "nofollow": bool(link.get("nofollow")),
                "rel": link.get("rel"),
                "anchor_text": link.get("anchor_text") or link.get("text"),
                "discovery_source": link.get("discovery_source"),
            }
        )
    rows.sort(
        key=lambda item: (
            bool(item["nofollow"]),
            str(item.get("source_domain") or ""),
            str(item.get("source_url") or ""),
        )
    )
    return rows[: _cap(limit, 25, 50)]


def _row_from_link(link: dict[str, Any]) -> dict[str, Any]:
    source = str(link.get("source_url") or "")
    target = str(link.get("target_url") or "")
    return {
        "source_url": source,
        "source_domain": hostname_of(source),
        "target_url": target,
        "target_domain": hostname_of(target),
        "nofollow": bool(link.get("nofollow")),
        "rel": link.get("rel"),
        "anchor_text": link.get("anchor_text") or link.get("text"),
        "is_internal": bool(link.get("is_internal")),
    }


def internal_link_rows(
    links: list[dict[str, Any]],
    *,
    domain: str,
    page: str | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Same-domain links from the crawler's site graph."""
    normalized_page = normalize_page(page) if page else None
    rows: list[dict[str, Any]] = []
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(source, domain) or not _host_matches(target, domain):
            continue
        if normalized_page:
            target_norm = normalize_url(target) or target.rstrip("/")
            if target_norm != normalized_page:
                continue
        rows.append(_row_from_link(link))
    rows.sort(key=lambda item: (str(item.get("source_url") or ""), str(item.get("target_url") or "")))
    return rows[: _cap(limit, 25, 50)]


def outbound_link_rows(
    links: list[dict[str, Any]],
    *,
    domain: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Links from the crawled domain to other hosts."""
    counts: dict[str, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(source, domain) or _host_matches(target, domain):
            continue
        row = _row_from_link(link)
        rows.append(row)
        host = row["target_domain"] or hostname_of(target)
        if not host:
            continue
        bucket = counts.setdefault(host, {"domain": host, "outbound_links": 0, "nofollow_links": 0})
        bucket["outbound_links"] += 1
        if row["nofollow"]:
            bucket["nofollow_links"] += 1
    rows.sort(key=lambda item: (str(item.get("target_domain") or ""), str(item.get("target_url") or "")))
    domains = sorted(counts.values(), key=lambda item: (-int(item["outbound_links"]), item["domain"]))
    return {
        "links": rows[: _cap(limit, 25, 50)],
        "domains": domains[: _cap(limit, 25, 50)],
    }


def strong_pages(
    links: list[dict[str, Any]],
    *,
    domain: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Pages on this domain with the most crawler inbound links (external + internal)."""
    by_page: dict[str, dict[str, Any]] = {}
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(target, domain):
            continue
        page = normalize_url(target) or target.rstrip("/")
        row = by_page.setdefault(
            page,
            {
                "url": page,
                "referring_domains": set(),
                "inbound_links": 0,
                "internal_inbound_links": 0,
                "dofollow_links": 0,
            },
        )
        if _host_matches(source, domain):
            row["internal_inbound_links"] += 1
        else:
            row["inbound_links"] += 1
            host = hostname_of(source)
            if host:
                row["referring_domains"].add(host)
        if not link.get("nofollow"):
            row["dofollow_links"] += 1
    ranked = []
    for page, row in by_page.items():
        referring = len(row["referring_domains"])
        ranked.append(
            {
                "url": page,
                "referring_domains": referring,
                "inbound_links": row["inbound_links"],
                "internal_inbound_links": row["internal_inbound_links"],
                "dofollow_links": row["dofollow_links"],
                "internal_page_strength": _score_from_counts(
                    referring + (1 if row["internal_inbound_links"] else 0),
                    row["inbound_links"] + row["internal_inbound_links"],
                    row["dofollow_links"],
                ),
            }
        )
    ranked.sort(
        key=lambda item: (
            -float(item["internal_page_strength"]),
            -int(item["inbound_links"]),
            -int(item["internal_inbound_links"]),
        )
    )
    return ranked[: _cap(limit, 10, 25)]


def indexed_page_rows(urls: list[dict[str, Any]], pages: list[dict[str, Any]], *, domain: str, limit: int = 25) -> list[dict[str, Any]]:
    pages_by_url_id = {str(page.get("url_id") or ""): page for page in pages}
    rows: list[dict[str, Any]] = []
    for url in urls:
        normalized = str(url.get("normalized_url") or url.get("url") or "")
        if not normalized or not _host_matches(normalized, domain):
            continue
        page = pages_by_url_id.get(str(url.get("id") or "")) or {}
        rows.append(
            {
                "url": normalized,
                "title": page.get("title") or url.get("title"),
                "http_status": page.get("http_status") or url.get("last_status_code"),
                "crawl_status": url.get("crawl_status"),
                "inlink_count": int(url.get("inlink_count") or 0),
            }
        )
    rows.sort(key=lambda item: (-int(item["inlink_count"] or 0), str(item["url"])))
    return rows[: _cap(limit, 25, 50)]


def risk_signal_rows(
    links: list[dict[str, Any]],
    urls: list[dict[str, Any]],
    *,
    domain: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Crawler-evident risk only: nofollow inbound and broken crawled targets."""
    failed = {
        str(row.get("normalized_url") or "").rstrip("/")
        for row in urls
        if row.get("normalized_url") and row.get("crawl_status") == "failed"
    }
    statuses = {
        str(row.get("normalized_url") or "").rstrip("/"): row.get("last_status_code")
        for row in urls
        if row.get("normalized_url") and row.get("last_status_code") is not None
    }
    rows: list[dict[str, Any]] = []
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        touches = _host_matches(source, domain) or _host_matches(target, domain)
        if not touches:
            continue
        reasons: list[str] = []
        if not _host_matches(source, domain) and _host_matches(target, domain) and link.get("nofollow"):
            reasons.append("nofollow_inbound")
        target_key = target.rstrip("/")
        status = statuses.get(target_key)
        if status is not None and int(status) >= 400:
            reasons.append("error_status")
        if target_key in failed:
            reasons.append("target_failed")
        if not reasons:
            continue
        row = _row_from_link(link)
        row["reasons"] = reasons
        rows.append(row)
    return rows[: _cap(limit, 25, 50)]


def graph_strength(
    links: list[dict[str, Any]],
    *,
    domain: str,
    page: str | None = None,
    metric: str = "internal_graph",
) -> dict[str, Any]:
    """Site-graph strength from same-domain inbound links the crawler indexed."""
    inbound = 0
    sources: set[str] = set()
    dofollow = 0
    latest = None
    normalized_page = normalize_page(page) if page else None
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        if not source or not target:
            continue
        if not _host_matches(source, domain) or not _host_matches(target, domain):
            continue
        if normalized_page:
            target_norm = normalize_url(target) or target.rstrip("/")
            if target_norm != normalized_page:
                continue
        inbound += 1
        host = hostname_of(source)
        if host:
            sources.add(host)
        if not link.get("nofollow"):
            dofollow += 1
        seen = link.get("last_seen_at") or link.get("first_seen_at")
        if seen and (latest is None or str(seen) > str(latest)):
            latest = seen
    signals = {
        "internal_inbound_links": inbound,
        "internal_source_hosts": len(sources),
        "dofollow_links": dofollow,
        "observed_at": latest,
    }
    if inbound <= 0:
        return {
            "metric": metric,
            "score": None,
            "status": "unavailable",
            "provider": INTERNAL_PROVIDER,
            "scale": SCALE,
            "observed_at": None,
            "licensed": False,
            "method": GRAPH_METHOD,
            "signals": {**signals, "status": "no_internal_links"},
            "disclaimer": (
                "Internal site-graph strength uses same-domain links the crawler indexed. "
                "It is not Ahrefs UR and not a Google metric."
            ),
        }
    return {
        "metric": metric,
        "score": _score_from_counts(len(sources), inbound, dofollow),
        "status": "estimated",
        "provider": INTERNAL_PROVIDER,
        "scale": SCALE,
        "observed_at": latest or _now(),
        "licensed": False,
        "method": GRAPH_METHOD,
        "signals": {**signals, "status": "measured"},
        "disclaimer": (
            "Internal site-graph strength uses same-domain links the crawler indexed. "
            "It is not Ahrefs UR and not a Google metric."
        ),
    }


def internal_strength(
    links: list[dict[str, Any]],
    *,
    domain: str | None = None,
    page: str | None = None,
    metric: str,
) -> dict[str, Any]:
    counts = _link_counts(links, domain=domain, page=page)
    internal_bonus = int(counts["internal_inbound_links"] or 0) if metric == "page_strength" else 0
    measured_inbound = int(counts["inbound_links"] or 0) + internal_bonus
    has_links = int(counts["referring_domains"] or 0) > 0 or measured_inbound > 0
    if not has_links:
        return {
            "metric": metric,
            "score": None,
            "status": "unavailable",
            "provider": INTERNAL_PROVIDER,
            "scale": SCALE,
            "observed_at": None,
            "licensed": False,
            "method": INTERNAL_METHOD,
            "signals": {**counts, "status": "no_crawler_backlinks"},
            "disclaimer": (
                "Internal link strength uses indexed crawler backlinks. "
                "It is not Ahrefs DR/UR and not a Google metric."
            ),
        }
    return {
        "metric": metric,
        "score": _score_from_counts(
            max(int(counts["referring_domains"] or 0), 1 if internal_bonus else 0),
            measured_inbound,
            int(counts["dofollow_links"] or 0) + internal_bonus,
        ),
        "status": "estimated",
        "provider": INTERNAL_PROVIDER,
        "scale": SCALE,
        "observed_at": counts["observed_at"] or _now(),
        "licensed": False,
        "method": INTERNAL_METHOD,
        "signals": {**counts, "status": "measured"},
        "disclaimer": (
            "Internal link strength uses indexed crawler backlinks. "
            "It is not Ahrefs DR/UR and not a Google metric."
        ),
    }
