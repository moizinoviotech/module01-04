"""AH-M05 Unlinked Mentions & Prospects service."""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.dr_ur.ratings import internal_strength, normalize_domain
from modules.module_02_backlinks.shared.discover_mentions import harvest_live_unlinked_corpus
from modules.module_02_backlinks.shared.page_text import html_to_text
from modules.module_02_backlinks.unlinked.analysis import (
    brand_search_name,
    find_link_prospects,
    find_unlinked_mentions,
    linked_mentions,
)
from modules.module_02_backlinks.unlinked.repository import Module02Error, get_unlinked_repository
from shared.crawler.store import get_store

IMPORT_SOURCES = {"authorized_import", "licensed_provider", "manual_review", "crm_export"}
MENTION_STATUSES = {"open", "linked", "dismissed"}
PROSPECT_STATUSES = {"open", "contacted", "linked", "dismissed"}


class UnlinkedMentionsService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_unlinked_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module02Error(
                "Module 02 tables are missing. Apply database/features/backlinks.sql."
            )
        self._ready = True

    async def run(
        self,
        user_id: str | None,
        brand: str,
        domain: str,
        competitors: list[str],
    ) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        brand_name = (brand or "").strip()
        if not tracked:
            raise Module02Error("Enter your domain, for example coffee.example")
        if len(brand_name) < 2:
            raise Module02Error("Enter the brand name to look for")
        brand_name = brand_search_name(brand_name, tracked)
        if len(brand_name) < 2:
            raise Module02Error("Enter the brand name people write on pages, for example HP, not only hp.com")
        competitor_list = sorted({normalize_domain(item) for item in competitors if normalize_domain(item)})
        if len(competitor_list) != len(competitors or []):
            raise Module02Error("Competitor entries must be valid domains")
        if tracked in competitor_list:
            raise Module02Error("Your own domain cannot be a competitor")

        try:
            live = await harvest_live_unlinked_corpus(brand_name, tracked, competitor_list)
        except Exception as exc:  # noqa: BLE001
            live = {
                "started": False,
                "fetched": 0,
                "fetched_urls": [],
                "message": (
                    f"Live mention search failed ({exc.__class__.__name__}). "
                    "Indexed crawler pages are still scanned. Nothing is invented."
                ),
            }

        store = get_store()
        raw_pages = await store.list_pages()
        urls = {str(row.get("id")): row for row in await store.list_urls()}
        pages = []
        for page in raw_pages:
            url_row = urls.get(str(page.get("url_id") or "")) or {}
            pages.append(
                {
                    "url": url_row.get("normalized_url") or page.get("final_url") or "",
                    "title": page.get("title") or "",
                    "headings": page.get("headings") or {},
                    "body_text": html_to_text(page.get("html")),
                }
            )
        links = await store.list_links()

        detected = find_unlinked_mentions(brand_name, tracked, pages, links)
        prospects = find_link_prospects(competitor_list, pages, links)

        live_urls = {
            str(url).rstrip("/")
            for url in (live.get("fetched_urls") or [])
            if url
        }
        ahrefs_urls = {
            str(url).rstrip("/")
            for url in (live.get("ahrefs_urls") or [])
            if url
        }
        stored_mentions = []
        for item in detected:
            page_key = str(item["page_url"] or "").rstrip("/")
            if page_key in ahrefs_urls:
                source = "ahrefs_api"
            elif page_key in live_urls:
                source = "live_serp"
            else:
                source = "crawler"
            existing = await self.repo.upsert_mention(
                user_id=user_id,
                brand=brand_name,
                tracked_domain=tracked,
                page_url=item["page_url"],
                page_domain=item["page_domain"],
                page_title=item["page_title"],
                mention_in=item["mention_in"],
                snippet=item["snippet"],
                source=source,
            )
            stored_mentions.append(existing)

        stored_prospects = []
        for item in prospects:
            source_key = str(item["source_url"] or "").rstrip("/")
            stored_prospects.append(
                await self.repo.upsert_prospect(
                    user_id=user_id,
                    competitor_domain=item["competitor_domain"],
                    source_domain=item["source_domain"],
                    source_url=item["source_url"],
                    source_title=item["source_title"],
                    competitor_url=item["competitor_url"],
                    anchor_text=item["anchor_text"],
                    rel=item["rel"],
                    nofollow=item["nofollow"],
                    source=(
                        "ahrefs_api"
                        if source_key in ahrefs_urls
                        else "live_serp"
                        if source_key in live_urls
                        else "crawler"
                    ),
                )
            )

        # Auto-remove: an open mention whose page now links to the tracked domain leaves the list.
        all_mentions = await self.repo.list_mentions(user_id, tracked)
        auto_linked = linked_mentions(all_mentions, links, tracked)
        for page_url in auto_linked:
            row = next((m for m in all_mentions if m["page_url"] == page_url), None)
            if row:
                await self.repo.update_mention(str(row["id"]), status="linked", notes="Link found on re-check")

        payload = await self.report(user_id, tracked, auto_linked=auto_linked)
        payload["live"] = live
        return payload

    async def report(
        self,
        user_id: str | None,
        tracked_domain: str | None = None,
        auto_linked: list[str] | None = None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        mentions = await self.repo.list_mentions(user_id, tracked_domain)
        prospects = await self.repo.list_prospects(user_id)
        store = get_store()
        links = await store.list_links()
        prospect_domains = sorted({p["source_domain"] for p in prospects})
        strengths = {
            name: internal_strength(links, domain=name, metric="domain_strength")
            for name in prospect_domains
        }
        mention_domains = sorted({m["page_domain"] for m in mentions})
        mention_strengths = {
            name: internal_strength(links, domain=name, metric="domain_strength")
            for name in mention_domains
        }
        open_mentions = [m for m in mentions if m.get("status") == "open"]
        open_prospects = [p for p in prospects if p.get("status") == "open"]
        return {
            "status": "ok",
            "domain": tracked_domain,
            "mentions": mentions,
            "prospects": prospects,
            "mention_strengths": mention_strengths,
            "prospect_strengths": strengths,
            "summary": {
                "mentions_open": len(open_mentions),
                "mentions_linked": len([m for m in mentions if m.get("status") == "linked"]),
                "mentions_dismissed": len([m for m in mentions if m.get("status") == "dismissed"]),
                "prospects_open": len(open_prospects),
                "prospects_contacted": len([p for p in prospects if p.get("status") == "contacted"]),
                "prospects_deduped_by_domain": len({p["source_domain"] for p in prospects}),
            },
            "auto_linked": auto_linked or [],
            "disclaimer": (
                "Unlinked mentions and link prospects come from Ahrefs Content Explorer when "
                "the key allows it, then live Google mention search (SerpAPI, then DataForSEO), "
                "fetched page HTML, indexed crawler pages, and competitor backlinks from Ahrefs "
                "or DataForSEO. A mention is kept only if the page contains the brand and has "
                "no href to you. Strength is an internal crawler estimate, not Ahrefs DR/UR. "
                "Rows are not invented."
            ),
        }

    async def import_mentions(self, user_id: str | None, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        await self.ensure_ready()
        if source not in IMPORT_SOURCES:
            raise Module02Error(
                "Mention imports need an authorized source such as authorized_import."
            )
        stored = []
        for row in rows:
            page_url = str(row.get("page_url") or row.get("url") or "").strip()
            if not page_url:
                raise Module02Error("Each imported mention needs a page_url")
            tracked = normalize_domain(row.get("tracked_domain") or row.get("domain") or "")
            if not tracked:
                raise Module02Error("Each imported mention needs a tracked_domain")
            page_domain = normalize_domain(page_url)
            if page_domain == tracked:
                raise Module02Error("The tracked domain's own pages are not unlinked mentions")
            mention_in = row.get("mention_in")
            stored.append(
                await self.repo.upsert_mention(
                    user_id=user_id,
                    brand=str(row.get("brand") or "").strip() or "imported",
                    tracked_domain=tracked,
                    page_url=page_url,
                    page_domain=page_domain,
                    page_title=row.get("page_title") or row.get("title"),
                    mention_in=mention_in if isinstance(mention_in, list) else ["body"],
                    snippet=row.get("snippet"),
                    source=source,
                )
            )
        return {
            "imported": len(stored),
            "mentions": stored,
            "disclaimer": "Imported mentions stay separate from crawler-measured rows via their source.",
        }

    async def update_mention(
        self, user_id: str | None, mention_id: str, status: str, notes: str | None
    ) -> dict[str, Any]:
        await self.ensure_ready()
        if status not in MENTION_STATUSES:
            raise Module02Error("status must be open, linked, or dismissed")
        existing = await self.repo.get_mention(mention_id)
        if not existing or str(existing.get("user_id")) != str(user_id):
            raise Module02Error("Mention not found")
        record = await self.repo.update_mention(mention_id, status=status, notes=notes)
        if not record:
            raise Module02Error("Mention not found")
        return record

    async def update_prospect(
        self, user_id: str | None, prospect_id: str, status: str, notes: str | None
    ) -> dict[str, Any]:
        await self.ensure_ready()
        if status not in PROSPECT_STATUSES:
            raise Module02Error("status must be open, contacted, linked, or dismissed")
        existing = await self.repo.get_prospect(prospect_id)
        if not existing or str(existing.get("user_id")) != str(user_id):
            raise Module02Error("Prospect not found")
        record = await self.repo.update_prospect(prospect_id, status=status, notes=notes)
        if not record:
            raise Module02Error("Prospect not found")
        return record


_service: UnlinkedMentionsService | None = None


def get_unlinked_service() -> UnlinkedMentionsService:
    global _service
    if _service is None:
        _service = UnlinkedMentionsService()
    return _service


def reset_unlinked_service() -> None:
    from modules.module_02_backlinks.shared.discover_mentions import reset_mention_discovery_cache

    global _service
    _service = None
    reset_mention_discovery_cache()
