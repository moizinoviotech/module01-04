"""AH-I05 Backlink intelligence and content gap analysis.

Everything is measured from crawler link/page records and imported ranking rows.
New/lost is a diff between rechecks. Broken checks error statuses and missing targets.
"""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.dr_ur.ratings import hostname_of, normalize_domain

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "your", "you", "are",
    "was", "were", "has", "have", "had", "not", "but", "all", "can", "will", "would",
    "should", "could", "about", "after", "before", "between", "their", "they", "them",
    "his", "her", "its", "our", "out", "who", "what", "when", "where", "which", "while",
    "than", "then", "too", "also", "more", "most", "other", "some", "such", "only",
    "over", "under", "again", "once", "here", "there", "how", "why", "any", "each",
    "these", "those", "via", "per", "off", "new", "use", "using", "used", "get", "got",
}


def _host_matches(url: str | None, domain: str) -> bool:
    host = hostname_of(str(url or "")) or ""
    if not host or not domain:
        return False
    return host == domain or host.endswith(f".{domain}")


def _norm(url: str | None) -> str:
    return str(url or "").strip().rstrip("/")


def link_key(source_url: str, target_url: str) -> tuple[str, str]:
    return (_norm(source_url), _norm(target_url))


def classify_links(
    domain: str,
    links: list[dict[str, Any]],
    page_statuses: dict[str, int],
    failed_urls: set[str],
) -> list[dict[str, Any]]:
    """Classify every link touching the tracked domain by scope, type, and health.

    Broken is measured evidence only: the target crawled with an error status, or the
    target was fetched and failed. Never-attempted targets are not marked broken.
    """
    tracked = normalize_domain(domain)
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for link in links:
        source = str(link.get("source_url") or "")
        target = str(link.get("target_url") or "")
        source_host_matches = _host_matches(source, tracked)
        target_host_matches = _host_matches(target, tracked)
        if not source_host_matches and not target_host_matches:
            continue
        if source_host_matches and target_host_matches:
            scope = "internal"
        elif source_host_matches:
            scope = "outgoing"
        else:
            scope = "inbound"
        nofollow = bool(link.get("nofollow"))
        status = link.get("rel") or ("nofollow" if nofollow else "")
        broken_reasons: list[str] = []
        target_norm = _norm(target)
        error_status = page_statuses.get(target_norm)
        if error_status is not None and int(error_status) >= 400:
            broken_reasons.append("error_status")
        if scope == "internal" and target_norm and target_norm in failed_urls:
            broken_reasons.append("target_failed")
        key = link_key(source, target)
        current = rows.get(key)
        seen = str(link.get("last_seen_at") or link.get("first_seen_at") or "")
        if current and seen <= str(current.get("last_seen_at") or ""):
            continue
        rows[key] = {
            "source_url": _norm(source),
            "target_url": _norm(target),
            "source_domain": normalize_domain(source),
            "target_domain": normalize_domain(target),
            "scope": scope,
            "link_type": "nofollow" if nofollow else "dofollow",
            "rel": status,
            "anchor_text": link.get("anchor_text") or "",
            "broken_reasons": broken_reasons,
            "target_status": error_status,
            "last_seen_at": seen,
        }
    return sorted(rows.values(), key=lambda item: (item["scope"], item["source_url"], item["target_url"]))


def diff_links(
    previous_active: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Return (new keys, lost keys) between the previous recheck and the current links."""
    previous_keys = {link_key(row.get("source_url"), row.get("target_url")) for row in previous_active}
    current_keys = {link_key(row.get("source_url"), row.get("target_url")) for row in current}
    return current_keys - previous_keys, previous_keys - current_keys


def linked_domains(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Distinct domains linked from the tracked site and domains linking to it."""
    outgoing: dict[str, int] = {}
    inbound: dict[str, int] = {}
    for row in rows:
        if row.get("scope") == "outgoing" and row.get("target_domain"):
            outgoing[row["target_domain"]] = outgoing.get(row["target_domain"], 0) + 1
        if row.get("scope") == "inbound" and row.get("source_domain"):
            inbound[row["source_domain"]] = inbound.get(row["source_domain"], 0) + 1
    return {
        "outgoing": [{"domain": name, "links": count} for name, count in sorted(outgoing.items(), key=lambda kv: (-kv[1], kv[0]))],
        "inbound": [{"domain": name, "links": count} for name, count in sorted(inbound.items(), key=lambda kv: (-kv[1], kv[0]))],
    }


def _content_tokens(text: str) -> list[str]:
    tokens = []
    for raw in "".join(ch.lower() if ch.isalnum() else " " for ch in (text or "")).split():
        if len(raw) >= 3 and raw not in _STOPWORDS and not raw.isdigit():
            tokens.append(raw)
    return tokens


def _page_phrases(title: str, headings: str, body: str) -> list[str]:
    """Candidate topic keywords: significant bigrams/trigrams from title and headings."""
    text = " ".join([title or "", headings or ""]).lower()
    tokens = _content_tokens(text)
    phrases = set()
    for size in (2, 3):
        for index in range(0, max(0, len(tokens) - size + 1)):
            phrase = " ".join(tokens[index : index + size])
            if len(phrase) >= 6:
                phrases.add(phrase)
    if not phrases:
        phrases.update(tokens)
    return sorted(phrases)


def crawl_keyword_gap(
    domain: str,
    competitors: list[str],
    pages: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    """Keywords competitor pages target but the tracked domain's pages do not.

    Returns {competitor_domain: {keyword: occurrences}}.
    """
    tracked = normalize_domain(domain)
    competitor_set = [normalize_domain(item) for item in competitors if normalize_domain(item)]
    mine: set[str] = set()
    theirs: dict[str, dict[str, int]] = {name: {} for name in competitor_set}
    for page in pages:
        page_domain = normalize_domain(page.get("url") or "")
        title = page.get("title") or ""
        headings = " ".join(item for values in (page.get("headings") or {}).values() for item in values)
        phrases = _page_phrases(title, headings, page.get("body_text") or "")
        if page_domain == tracked:
            mine.update(phrases)
        elif page_domain in theirs:
            counts = theirs[page_domain]
            for phrase in phrases:
                counts[phrase] = counts.get(phrase, 0) + 1
    return {
        competitor: {phrase: count for phrase, count in sorted(keywords.items()) if phrase not in mine}
        for competitor, keywords in theirs.items()
    }


def rank_keyword_gap(
    domain: str,
    competitor_rows: list[dict[str, Any]],
    tracked_rows: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    """Keywords where a competitor has an imported ranking but the tracked domain does not."""
    tracked = normalize_domain(domain)
    mine = {str(row.get("keyword") or "").strip().lower() for row in tracked_rows if row.get("keyword")}
    gaps: dict[str, dict[str, int]] = {}
    for row in competitor_rows:
        competitor = normalize_domain(row.get("domain") or "")
        keyword = str(row.get("keyword") or "").strip().lower()
        if not competitor or not keyword or competitor == tracked or keyword in mine:
            continue
        bucket = gaps.setdefault(competitor, {})
        bucket[keyword] = bucket.get(keyword, 0) + 1
    return gaps
