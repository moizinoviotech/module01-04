"""SE-M04 Risk signals for backlink review.

Every signal is a heuristic measured from crawler data. A flag means "human should look",
never "this link is harmful". Nothing here triggers removal or outreach by itself.
"""
from __future__ import annotations

from typing import Any

COMMERCIAL_ANCHOR_TERMS = {
    "buy", "cheap", "discount", "sale", "casino", "pills", "loan", "payday",
    "crypto", "betting", "viagra", "free money", "earn money", "no deposit",
}

SUSPICIOUS_TLDS = {
    "xyz", "top", "buzz", "click", "link", "loan", "online", "casa", "work",
    "monster", "quest", "rest", "sbs", "cfd", 
}

SITEWIDE_MIN_TARGET_DOMAINS = 5

FLAG_TYPES = {
    "broken_target": "The link target returned an error or failed when fetched.",
    "sitewide_links": "The same source domain and anchor point at many different target domains.",
    "commercial_anchor": "The anchor text contains commercial or spam-flavored terms.",
    "weak_source": "The source domain has almost no measured link strength.",
    "suspicious_source_tld": "The source domain uses a TLD that is frequently abused.",
    "manual_review": "Flagged by a person for review.",
}


def _anchor_terms(anchor: str) -> set[str]:
    return {
        token
        for token in "".join(ch.lower() if ch.isalnum() else " " for ch in (anchor or "")).split()
        if token
    }


def detect_risk_flags(
    link_rows: list[dict[str, Any]],
    domain_strength: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Flag link rows for human review. Pure measurement, no verdicts."""
    flags: list[dict[str, Any]] = []
    strength_by_domain = domain_strength or {}

    # Same source domain + anchor pointing at many different target domains.
    combos: dict[tuple[str, str], set[str]] = {}
    for row in link_rows:
        source_domain = str(row.get("source_domain") or "")
        anchor = str(row.get("anchor_text") or "").strip().lower()
        target_domain = str(row.get("target_domain") or "")
        if not source_domain or not anchor or not target_domain:
            continue
        combos.setdefault((source_domain, anchor), set()).add(target_domain)

    def add(row: dict[str, Any], flag_type: str, detail: dict[str, Any]) -> None:
        flags.append(
            {
                "domain": row.get("domain"),
                "source_url": row.get("source_url"),
                "target_url": row.get("target_url"),
                "flag_type": flag_type,
                "signal_detail": detail,
            }
        )

    for row in link_rows:
        source_domain = str(row.get("source_domain") or "")
        anchor = str(row.get("anchor_text") or "")
        target_domain = str(row.get("target_domain") or "")
        if row.get("status") == "broken":
            add(row, "broken_target", {"reasons": row.get("broken_reasons") or [], "status": "broken"})
        if source_domain and (source_domain, anchor.strip().lower()) in combos and len(
            combos[(source_domain, anchor.strip().lower())]
        ) >= SITEWIDE_MIN_TARGET_DOMAINS:
            add(
                row,
                "sitewide_links",
                {"target_domains": sorted(combos[(source_domain, anchor.strip().lower())])},
            )
        terms = _anchor_terms(anchor)
        if terms & COMMERCIAL_ANCHOR_TERMS:
            add(row, "commercial_anchor", {"terms": sorted(terms & COMMERCIAL_ANCHOR_TERMS)})
        tld = source_domain.rsplit(".", 1)[-1] if "." in source_domain else ""
        if tld in {item.strip() for item in SUSPICIOUS_TLDS}:
            add(row, "suspicious_source_tld", {"tld": tld})
        strength = (strength_by_domain.get(source_domain) or {}).get("score")
        if strength is not None and float(strength) < 5.0:
            add(row, "weak_source", {"strength": float(strength)})
    return flags


def pipeline_counts(items: list[dict[str, Any]], final_statuses: set[str]) -> dict[str, int]:
    stages = ["open", "contacted", "replied", *sorted(final_statuses), "dismissed"]
    counts = {stage: 0 for stage in stages}
    for item in items:
        status = str(item.get("status") or "open")
        counts[status] = counts.get(status, 0) + 1
    return counts
