"""SE-I08 Backlink and link building report helpers.

All numbers are computed from the same stored link-intelligence snapshot, so a bulk
report and a single-domain report always reconcile for the same index snapshot.
"""
from __future__ import annotations

import csv
import io
from typing import Any

LIVE_STATUSES = ("active", "new", "broken")


def parse_bulk_domains(text: str) -> list[str]:
    """Accept comma/newline separated domains or CSV content (optionally with a header)."""
    raw = (text or "").strip()
    if not raw:
        return []
    domains: list[str] = []
    if "," not in raw and "\n" not in raw:
        return [raw] if "." in raw else []
    sample = raw[:2048]
    try:
        rows = list(csv.reader(io.StringIO(sample)))
    except csv.Error:
        rows = []
    has_header = bool(rows) and any("domain" in str(cell).lower() for cell in rows[0])
    if has_header:
        header = [str(cell).strip().lower() for cell in rows[0]]
        index = header.index("domain") if "domain" in header else 0
        candidates = [row[index] for row in rows[1:] if len(row) > index]
    elif rows and len(rows[0]) == 1:
        candidates = [row[0] for row in rows]
    else:
        candidates = raw.replace("\n", ",").split(",")
    for item in candidates:
        value = str(item).strip().lower()
        if value and "." in value and value not in domains:
            domains.append(value)
    return domains


def profile_from_rows(domain: str, link_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Profile summary for one domain from stored link-intelligence rows."""
    live = [row for row in link_rows if row.get("status") in LIVE_STATUSES]
    scopes = {name: len([row for row in live if row.get("scope") == name]) for name in ("internal", "outgoing", "inbound")}
    types = {
        "dofollow": len([row for row in live if row.get("link_type") == "dofollow"]),
        "nofollow": len([row for row in live if row.get("link_type") == "nofollow"]),
    }
    linked_domains = {
        "outgoing": len({row.get("target_domain") for row in live if row.get("scope") == "outgoing" and row.get("target_domain")}),
        "inbound": len({row.get("source_domain") for row in live if row.get("scope") == "inbound" and row.get("source_domain")}),
    }
    return {
        "domain": domain,
        "links_total": len(live),
        "scopes": scopes,
        "link_types": types,
        "linked_domains": linked_domains,
        "broken": len([row for row in link_rows if row.get("status") == "broken"]),
        "lost": len([row for row in link_rows if row.get("status") == "lost"]),
        "new": len([row for row in link_rows if row.get("status") == "new"]),
        "indexed": bool(live) or bool(link_rows),
    }


def trend_from_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Chronological trend series from stored recheck snapshots."""
    ordered = sorted(runs, key=lambda item: str(item.get("created_at") or ""))
    return [
        {
            "date": str(run.get("created_at") or "")[:10],
            "new": int(run.get("new_count") or 0),
            "lost": int(run.get("lost_count") or 0),
            "broken": int(run.get("broken_count") or 0),
            "gaps": int(run.get("gap_count") or 0),
        }
        for run in ordered
    ]


def data_quality(
    domain: str,
    link_rows: list[dict[str, Any]],
    runs: list[dict[str, Any]],
    store_counts: dict[str, int],
) -> dict[str, Any]:
    """Honest quality panel: coverage, freshness, and limits of the internal index."""
    latest = str(runs[0].get("created_at") or "") if runs else None
    return {
        "domain": domain,
        "index_pages": store_counts.get("pages"),
        "index_links": store_counts.get("links"),
        "index_domains": store_counts.get("domains"),
        "stored_rows": len(link_rows),
        "rechecks": len(runs),
        "last_rec": latest,
        "freshness": "measured" if latest else "never_rechecked",
        "limitations": (
            "Figures come only from this project's own crawler index. They are not the whole web, "
            "not Ahrefs, and not Google. Third-party index rows stay empty until a licensed source is connected."
        ),
    }
