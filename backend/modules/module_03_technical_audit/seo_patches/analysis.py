"""AH-M07 SEO patch suggestions and diffs."""
from __future__ import annotations

import difflib
from typing import Any

TITLE_MAX_LENGTH = 60
META_MAX_LENGTH = 160

PATCH_FIELDS = ("title", "meta_description")
PATCH_STATUSES = ("suggested", "approved", "applied", "rejected", "rolled_back")
OPEN_STATUSES = ("suggested", "approved")


def suggest_metadata_fixes(page: dict[str, Any]) -> list[dict[str, Any]]:
    """Metadata fixes suggested from one crawled page. Suggestions, not verdicts."""
    url = str(page.get("url") or "")
    title = str(page.get("title") or "").strip()
    meta = str(page.get("meta_description") or "").strip()
    headings = page.get("headings") or {}
    h1 = " ".join(item for item in (headings.get("h1") or []) if item).strip()
    body_text = str(page.get("body_text") or "").strip()
    suggestions: list[dict[str, Any]] = []
    if not title:
        proposed = h1 or url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ").title()
        if proposed:
            suggestions.append(
                {
                    "page_url": url,
                    "field": "title",
                    "current_value": "",
                    "proposed_value": proposed[:TITLE_MAX_LENGTH],
                    "reason": "missing_title",
                }
            )
    elif len(title) > TITLE_MAX_LENGTH:
        suggestions.append(
            {
                "page_url": url,
                "field": "title",
                "current_value": title,
                "proposed_value": title[:TITLE_MAX_LENGTH].rsplit(" ", 1)[0],
                "reason": "title_too_long",
            }
        )
    if not meta:
        source = body_text or h1
        if source:
            snippet = " ".join(source.split())[:META_MAX_LENGTH]
            suggestions.append(
                {
                    "page_url": url,
                    "field": "meta_description",
                    "current_value": "",
                    "proposed_value": snippet,
                    "reason": "missing_meta_description",
                }
            )
    return suggestions


def unified_diff(previous: str, proposed: str, field: str) -> str:
    """Line diff preview between the current and proposed metadata value."""
    before = (previous or "").splitlines() or [""]
    after = (proposed or "").splitlines() or [""]
    return "\n".join(
        difflib.unified_diff(
            before,
            after,
            fromfile=f"current {field}",
            tofile=f"proposed {field}",
            lineterm="",
        )
    )
