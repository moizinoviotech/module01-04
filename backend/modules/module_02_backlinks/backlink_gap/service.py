"""AH-I05 Backlink Intelligence & Content Gap service."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.backlink_gap.analysis import (
    classify_links,
    crawl_keyword_gap,
    diff_links,
    linked_domains,
    rank_keyword_gap,
)
from modules.module_02_backlinks.backlink_gap.repository import get_gap_repository
from modules.module_02_backlinks.dr_ur.ratings import normalize_domain
from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.shared.harvest import harvest_indexed_links
from modules.module_02_backlinks.shared.page_text import html_to_text
from shared.crawler.store import get_store
from shared.database.connection import connect_sync

GAP_STATUSES = {"open", "dismissed"}
LINK_STATUSES = {"active", "new", "lost", "broken", "dismissed"}
LIVE_STATUSES = ("active", "new", "broken")


class BacklinkGapService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_gap_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module02Error(
                "Module 02 tables are missing. Apply database/features/backlinks.sql."
            )
        self._ready = True

    async def recheck(self, user_id: str | None, domain: str, competitors: list[str]) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        if not tracked:
            raise Module02Error("Enter your domain, for example coffee.example")
        competitor_list = sorted({normalize_domain(item) for item in competitors if normalize_domain(item)})
        if tracked in competitor_list:
            raise Module02Error("Your own domain cannot be a competitor")

        harvest = await harvest_indexed_links(tracked, competitors=competitor_list, discover=False)
        store = get_store()
        links = await store.list_links()
        urls = await store.list_urls()
        raw_pages = await store.list_pages()
        failed_urls = {
            str(row.get("normalized_url") or "").rstrip("/")
            for row in urls
            if row.get("normalized_url") and row.get("crawl_status") == "failed"
        }
        page_statuses: dict[str, int] = {}
        pages: list[dict[str, Any]] = []
        for page in raw_pages:
            final_url = str(page.get("final_url") or "").rstrip("/")
            if page.get("http_status") is not None and final_url:
                page_statuses[final_url] = int(page.get("http_status"))
            pages.append(
                {
                    "url": final_url,
                    "title": page.get("title") or "",
                    "headings": page.get("headings") or {},
                    "body_text": html_to_text(page.get("html")),
                }
            )

        current = classify_links(tracked, links, page_statuses, failed_urls)
        previous = await self.repo.list_link_rows(user_id, tracked)
        previous_by_key = {
            (str(row.get("source_url") or ""), str(row.get("target_url") or "")): row
            for row in previous
        }
        previous_live = [
            row for row in previous if row.get("status") in LIVE_STATUSES
        ]
        new_keys, lost_keys = diff_links(previous_live, current)

        stored_rows = []
        bulk_rows = []
        for row in current:
            key = (row["source_url"], row["target_url"])
            prior = previous_by_key.get(key) or {}
            if prior.get("status") == "dismissed":
                continue  # user-dismissed rows are not resurrected by a recheck
            if row["broken_reasons"]:
                status = "broken"
            elif key in new_keys and not prior:
                status = "new"
            else:
                status = "active"
            bulk_rows.append({"user_id": user_id, "domain": tracked, "status": status, **row})
        stored_rows = await self.repo.upsert_link_rows(bulk_rows)

        lost_rows = []
        for row in previous:
            key = (str(row.get("source_url") or ""), str(row.get("target_url") or ""))
            if key in lost_keys and row.get("status") in LIVE_STATUSES:
                updated = await self.repo.update_link_row(str(row["id"]), status="lost")
                if updated:
                    lost_rows.append(updated)

        crawl_gaps = crawl_keyword_gap(tracked, competitor_list, pages)
        rank_gaps = self._rank_gaps(user_id, tracked)
        gap_rows = []
        for competitor in competitor_list:
            merged: dict[str, dict[str, Any]] = {}
            for keyword, count in (crawl_gaps.get(competitor) or {}).items():
                merged.setdefault(keyword, {"occurrences": 0, "sources": set()})
                merged[keyword]["occurrences"] += count
                merged[keyword]["sources"].add("crawl")
            for keyword, count in (rank_gaps.get(competitor) or {}).items():
                merged.setdefault(keyword, {"occurrences": 0, "sources": set()})
                merged[keyword]["occurrences"] += count
                merged[keyword]["sources"].add("rank_tracker")
            for keyword, payload in merged.items():
                gap_rows.append(
                    {
                        "user_id": user_id,
                        "domain": tracked,
                        "competitor_domain": competitor,
                        "keyword": keyword,
                        "occurrences": payload["occurrences"],
                        "sources": sorted(payload["sources"]),
                    }
                )
        await self.repo.upsert_gap_rows(gap_rows)
        gap_count = len(gap_rows)

        await self.repo.add_run(
            user_id=user_id,
            domain=tracked,
            new_count=len([row for row in stored_rows if row.get("status") == "new"]),
            lost_count=len(lost_rows),
            broken_count=len([row for row in stored_rows if row.get("status") == "broken"]),
            gap_count=gap_count,
            competitors=competitor_list,
        )
        payload = await self.report(user_id, tracked)
        payload["harvest"] = {
            "harvested": harvest.get("harvested"),
            "reason": harvest.get("reason"),
            "pages_indexed": harvest.get("pages_indexed") or 0,
            "stored_links": harvest.get("stored_links") or 0,
            "domains_crawled": [
                item.get("domain") for item in (harvest.get("crawls") or []) if item.get("domain")
            ],
        }
        return payload

    def _rank_gaps(self, user_id: str | None, tracked: str) -> dict[str, dict[str, int]]:
        """Keywords competitors rank for but the tracked domain does not (imported rankings)."""

        def _load() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            with connect_sync() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, domain FROM kr_rank_projects WHERE user_id = %s",
                        (user_id,),
                    )
                    projects = cur.fetchall() or []
                    if not projects:
                        return [], []
                    project_ids = [row["id"] for row in projects]
                    cur.execute(
                        "SELECT id, keyword FROM kr_tracked_keywords WHERE project_id = ANY(%s)",
                        (project_ids,),
                    )
                    keywords = {str(row["id"]): str(row["keyword"] or "") for row in cur.fetchall() or []}
                    cur.execute(
                        """
                        SELECT DISTINCT ON (project_id, tracked_keyword_id, domain)
                            project_id, tracked_keyword_id, domain, position, position_status
                        FROM kr_rankings
                        WHERE project_id = ANY(%s)
                        ORDER BY project_id, tracked_keyword_id, domain, checked_at DESC
                        """,
                        (project_ids,),
                    )
                    rows = cur.fetchall() or []
                conn.commit()
            competitor_rows = []
            tracked_rows = []
            for row in rows:
                keyword = keywords.get(str(row.get("tracked_keyword_id") or ""))
                if row.get("position_status") == "unavailable" or row.get("position") is None:
                    continue
                payload = {"keyword": keyword, "domain": row.get("domain")}
                if normalize_domain(row.get("domain")) == tracked:
                    tracked_rows.append(payload)
                else:
                    competitor_rows.append(payload)
            return competitor_rows, tracked_rows

        try:
            competitor_rows, tracked_rows = _load()
        except Exception:
            return {}
        return rank_keyword_gap(tracked, competitor_rows, tracked_rows)

    async def report(self, user_id: str | None, domain: str) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        rows = await self.repo.list_link_rows(user_id, tracked)
        gaps = await self.repo.list_gaps(user_id, tracked)
        runs = await self.repo.list_runs(user_id, tracked)
        by_status = {name: [row for row in rows if row.get("status") == name] for name in ("new", "active", "lost", "broken", "dismissed")}
        scopes = {name: len([row for row in rows if row.get("scope") == name and row.get("status") in LIVE_STATUSES]) for name in ("internal", "outgoing", "inbound")}
        return {
            "status": "ok",
            "domain": tracked,
            "links": rows,
            "groups": by_status,
            "scopes": scopes,
            "linked_domains": linked_domains([row for row in rows if row.get("status") in LIVE_STATUSES]),
            "gaps": gaps,
            "history": runs,
            "summary": {
                "new": len(by_status["new"]),
                "active": len(by_status["active"]),
                "lost": len(by_status["lost"]),
                "broken": len(by_status["broken"]),
                "dismissed": len(by_status["dismissed"]),
                "gaps_open": len([gap for gap in gaps if gap.get("status") == "open"]),
            },
            "disclaimer": (
                "Recheck crawls your domain and up to two competitors (two pages each), then diffs "
                "indexed crawler records. New, lost, broken, internal, outgoing, and inbound links "
                "are measured from that index. Content gaps combine crawled page topics with imported "
                "ranking rows. No third-party backlink index is used and nothing is invented."
            ),
        }

    async def update_gap(self, user_id: str | None, gap_id: str, status: str, notes: str | None) -> dict[str, Any]:
        await self.ensure_ready()
        if status not in GAP_STATUSES:
            raise Module02Error("status must be open or dismissed")
        existing = await self.repo.get_gap(gap_id)
        if not existing or str(existing.get("user_id")) != str(user_id):
            raise Module02Error("Gap row not found")
        record = await self.repo.update_gap(gap_id, status=status, notes=notes)
        if not record:
            raise Module02Error("Gap row not found")
        return record

    async def update_link(self, user_id: str | None, row_id: str, status: str, notes: str | None) -> dict[str, Any]:
        await self.ensure_ready()
        if status not in LINK_STATUSES:
            raise Module02Error("status must be active, new, lost, broken, or dismissed")
        existing = await self.repo.get_link_row(row_id)
        if not existing or str(existing.get("user_id")) != str(user_id):
            raise Module02Error("Link row not found")
        record = await self.repo.update_link_row(row_id, status=status, notes=notes)
        if not record:
            raise Module02Error("Link row not found")
        return record


_service: BacklinkGapService | None = None


def get_gap_service() -> BacklinkGapService:
    global _service
    if _service is None:
        _service = BacklinkGapService()
    return _service


def reset_gap_service() -> None:
    global _service
    _service = None
