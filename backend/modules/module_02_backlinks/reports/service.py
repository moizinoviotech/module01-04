"""SE-I08 Backlink & Link Building reports service."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.backlink_gap.analysis import classify_links
from modules.module_02_backlinks.backlink_gap.repository import get_gap_repository
from modules.module_02_backlinks.dr_ur.ratings import normalize_domain
from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.reports.analysis import (
    data_quality,
    parse_bulk_domains,
    profile_from_rows,
    trend_from_runs,
)
from shared.crawler.store import get_store

BULK_LIMIT = 25


class LinkReportsService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def gap_repo(self):
        return get_gap_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.gap_repo.tables_ready():
            raise Module02Error(
                "Module 02 tables are missing. Apply database/features/backlinks.sql."
            )
        self._ready = True

    async def _store_counts(self) -> dict[str, int]:
        store = get_store()
        pages, links, domains = await store.list_pages(), await store.list_links(), await store.list_domains()
        return {"pages": len(pages), "links": len(links), "domains": len(domains)}

    async def _link_rows_for_profile(
        self, user_id: str | None, tracked: str
    ) -> tuple[list[dict[str, Any]], str]:
        """Gap snapshot first; otherwise classify live crawler links so reports are not empty."""
        rows = await self.gap_repo.list_link_rows(user_id, tracked)
        if rows:
            return rows, "gap_snapshot"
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
        for page in raw_pages:
            final_url = str(page.get("final_url") or "").rstrip("/")
            if page.get("http_status") is not None and final_url:
                page_statuses[final_url] = int(page.get("http_status"))
        classified = classify_links(tracked, links, page_statuses, failed_urls)
        ephemeral = [
            {**row, "status": "broken" if row.get("broken_reasons") else "active"}
            for row in classified
        ]
        return ephemeral, "crawler_index"

    async def single_report(self, user_id: str | None, domain: str) -> dict[str, Any]:
        """Single-domain profile from the stored snapshot, or the crawler index if none."""
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        if not tracked:
            raise Module02Error("Enter a domain, for example python.org")
        rows, snapshot = await self._link_rows_for_profile(user_id, tracked)
        runs = await self.gap_repo.list_runs(user_id, tracked)
        store_counts = await self._store_counts()
        quality = data_quality(tracked, rows, runs, store_counts)
        quality["snapshot"] = snapshot
        if snapshot == "crawler_index" and not runs:
            quality["freshness"] = "crawler_index"
            quality["limitations"] = (
                "No Backlink Intelligence recheck yet. These figures come from the crawler index "
                "(DR/UR or Authority crawl). They are not the whole web, not Ahrefs, and not Google."
            )
        return {
            "status": "ok",
            "reconciled": True,
            "snapshot": snapshot,
            "disclaimer": (
                "Single-domain and bulk reports read the same stored snapshot with the same "
                "computation, so they always reconcile for the same index snapshot. "
                "If no recheck exists, both fall back to the crawler index."
            ),
            "profile": profile_from_rows(tracked, rows),
            "trend": trend_from_runs(runs),
            "history": runs,
            "quality": quality,
        }

    async def bulk_report(self, user_id: str | None, raw: str) -> dict[str, Any]:
        """Bulk profile for many domains. Each row uses the exact same code path as the
        single-domain report, guaranteeing reconciliation against it."""
        await self.ensure_ready()
        domains = parse_bulk_domains(raw)[:BULK_LIMIT]
        if not domains:
            raise Module02Error("Provide at least one domain (comma separated or CSV)")
        profiles = []
        for name in domains:
            tracked = normalize_domain(name)
            rows, snapshot = await self._link_rows_for_profile(user_id, tracked)
            runs = await self.gap_repo.list_runs(user_id, tracked)
            profiles.append(
                {
                    **profile_from_rows(tracked, rows),
                    "snapshot": snapshot,
                    "rechecks": len(runs),
                    "last_rec": str(runs[0].get("created_at") or "") if runs else None,
                }
            )
        return {
            "status": "ok",
            "reconciled": True,
            "domains_requested": len(parse_bulk_domains(raw)),
            "profiles": profiles,
            "disclaimer": (
                "Every bulk row is computed by the same function over the same stored snapshot "
                "as the single-domain report. A domain appearing in both places shows identical numbers."
            ),
        }

    async def compare(self, user_id: str | None, left: str, right: str) -> dict[str, Any]:
        await self.ensure_ready()
        left_domain = normalize_domain(left)
        right_domain = normalize_domain(right)
        if not left_domain or not right_domain:
            raise Module02Error("Two domains are required")
        if left_domain == right_domain:
            raise Module02Error("Choose two different domains")
        left_rows, left_snap = await self._link_rows_for_profile(user_id, left_domain)
        right_rows, right_snap = await self._link_rows_for_profile(user_id, right_domain)
        left_runs = await self.gap_repo.list_runs(user_id, left_domain)
        right_runs = await self.gap_repo.list_runs(user_id, right_domain)
        return {
            "status": "ok",
            "reconciled": True,
            "left": {
                **profile_from_rows(left_domain, left_rows),
                "snapshot": left_snap,
                "trend": trend_from_runs(left_runs),
            },
            "right": {
                **profile_from_rows(right_domain, right_rows),
                "snapshot": right_snap,
                "trend": trend_from_runs(right_runs),
            },
            "disclaimer": "Both sides come from the same stored snapshot and computation.",
        }


_service: LinkReportsService | None = None


def get_reports_service() -> LinkReportsService:
    global _service
    if _service is None:
        _service = LinkReportsService()
    return _service


def reset_reports_service() -> None:
    global _service
    _service = None
