"""AH-M07 SEO Patches service: suggest, preview, approve, apply, rollback."""
from __future__ import annotations

from typing import Any

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.seo_patches.analysis import (
    PATCH_FIELDS,
    suggest_metadata_fixes,
    unified_diff,
)
from modules.module_03_technical_audit.seo_patches.repository import get_patch_repository
from modules.module_02_backlinks.dr_ur.ratings import normalize_domain
from modules.module_02_backlinks.shared.page_text import html_to_text
from shared.crawler.store import get_store


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


class SeoPatchesService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_patch_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module03Error(
                "Module 03 tables are missing. Apply the SEO patches migration."
            )
        self._ready = True

    async def suggest(self, user_id: str | None, domain: str | None = None) -> dict[str, Any]:
        """Create metadata fix suggestions from crawled pages."""
        await self.ensure_ready()
        store = get_store()
        raw_pages = await store.list_pages()
        urls = {str(row.get("id")): row for row in await store.list_urls()}
        tracked = normalize_domain(domain) if domain else None
        created = 0
        skipped = 0
        for page in raw_pages:
            url_row = urls.get(str(page.get("url_id") or "")) or {}
            url = str(url_row.get("normalized_url") or page.get("final_url") or "")
            if not url:
                continue
            if tracked and not str(url_row.get("hostname") or "").lower().endswith(tracked):
                if normalize_domain(url) != tracked:
                    continue
            enriched = {
                "url": url,
                "title": page.get("title") or "",
                "meta_description": page.get("meta_description") or "",
                "headings": page.get("headings") or {},
                "body_text": html_to_text(page.get("html")),
            }
            for item in suggest_metadata_fixes(enriched):
                _record, was_created = await self.repo.upsert_patch(
                    user_id=user_id, page_title=page.get("title"), **item
                )
                if was_created:
                    created += 1
                else:
                    skipped += 1
        return {
            "status": "ok",
            "suggestions_created": created,
            "open_already": skipped,
            "disclaimer": (
                "Suggestions are internal heuristics from crawled content. Review the diff, "
                "approve explicitly, and keep rollback in mind before applying."
            ),
        }

    async def create(self, user_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        await self.ensure_ready()
        field = str(payload.get("field") or "").strip()
        if field not in PATCH_FIELDS:
            raise Module03Error("field must be title or meta_description")
        if not str(payload.get("page_url") or "").strip():
            raise Module03Error("page_url is required")
        saved, _created = await self.repo.upsert_patch(
            user_id=user_id,
            page_url=str(payload.get("page_url")).strip(),
            page_title=payload.get("page_title"),
            field=field,
            current_value=str(payload.get("current_value") or ""),
            proposed_value=str(payload.get("proposed_value") or ""),
            reason=payload.get("reason") or "manual",
        )
        return saved

    async def list_patches(self, user_id: str | None, status: str | None = None, domain: str | None = None) -> dict[str, Any]:
        await self.ensure_ready()
        rows = await self.repo.list_patches(user_id, status)
        tracked = normalize_domain(domain) if domain else None
        if tracked:
            rows = [row for row in rows if normalize_domain(row.get("page_url")) == tracked]
        counts: dict[str, int] = {}
        for row in await self.repo.list_patches(user_id):
            if tracked and normalize_domain(row.get("page_url")) != tracked:
                continue
            counts[row["status"]] = counts.get(row["status"], 0) + 1
        return {
            "status": "ok",
            "patches": rows,
            "counts": counts,
            "disclaimer": (
                "A patch is never applied automatically. Applying requires explicit approval, "
                "and rollback restores the prior version."
            ),
        }

    async def diff(self, user_id: str | None, patch_id: str) -> dict[str, Any]:
        """Metadata diff preview for review before any decision."""
        await self.ensure_ready()
        patch = await self._owned(user_id, patch_id)
        return {
            "patch_id": patch_id,
            "page_url": patch.get("page_url"),
            "field": patch.get("field"),
            "status": patch.get("status"),
            "current_value": patch.get("current_value") or "",
            "proposed_value": patch.get("proposed_value") or "",
            "previous_value": patch.get("previous_value"),
            "diff": unified_diff(
                str(patch.get("current_value") or ""),
                str(patch.get("proposed_value") or ""),
                str(patch.get("field") or ""),
            ),
        }

    async def approve(self, user_id: str | None, patch_id: str, notes: str | None) -> dict[str, Any]:
        await self.ensure_ready()
        patch = await self._owned(user_id, patch_id)
        if patch.get("status") != "suggested":
            raise Module03Error("Only suggested patches can be approved")
        return await self.repo.update_patch(patch_id, status="approved", notes=notes, decided_at=_now())

    async def reject(self, user_id: str | None, patch_id: str, notes: str | None) -> dict[str, Any]:
        await self.ensure_ready()
        patch = await self._owned(user_id, patch_id)
        if patch.get("status") not in ("suggested", "approved"):
            raise Module03Error("Only suggested or approved patches can be rejected")
        return await self.repo.update_patch(patch_id, status="rejected", notes=notes, decided_at=_now())

    async def apply(self, user_id: str | None, patch_id: str, notes: str | None) -> dict[str, Any]:
        """Apply an approved patch: snapshots the previous value for rollback."""
        await self.ensure_ready()
        patch = await self._owned(user_id, patch_id)
        if patch.get("status") != "approved":
            raise Module03Error("Only approved patches can be applied")
        return await self.repo.update_patch(
            patch_id,
            status="applied",
            previous_value=patch.get("current_value") or "",
            current_value=patch.get("proposed_value") or "",
            notes=notes,
            applied_at=_now(),
        )

    async def rollback(self, user_id: str | None, patch_id: str, notes: str | None) -> dict[str, Any]:
        """Restore the prior version of an applied patch."""
        await self.ensure_ready()
        patch = await self._owned(user_id, patch_id)
        if patch.get("status") != "applied":
            raise Module03Error("Only applied patches can be rolled back")
        previous = patch.get("previous_value")
        if previous is None:
            raise Module03Error("This patch has no recorded prior version to restore")
        return await self.repo.update_patch(
            patch_id,
            status="rolled_back",
            current_value=previous,
            notes=notes,
            rolled_back_at=_now(),
        )

    async def _owned(self, user_id: str | None, patch_id: str) -> dict[str, Any]:
        patch = await self.repo.get_patch(patch_id)
        if not patch or str(patch.get("user_id")) != str(user_id):
            raise Module03Error("Patch not found")
        return patch


_service: SeoPatchesService | None = None


def get_patches_service() -> SeoPatchesService:
    global _service
    if _service is None:
        _service = SeoPatchesService()
    return _service


def reset_patches_service() -> None:
    global _service
    _service = None
