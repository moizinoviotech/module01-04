"""SE-M04 Backlink risk review and outreach service.

A flagged link only ever queues a review. Removal or outreach happens only after a
human approves the review, and even then the result is a tracked suggestion, never an
automatic action.
"""
from __future__ import annotations

from typing import Any

from modules.module_02_backlinks.backlink_gap.repository import get_gap_repository
from modules.module_02_backlinks.dr_ur.ratings import internal_strength, normalize_domain
from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.risk_outreach.analysis import FLAG_TYPES, detect_risk_flags, pipeline_counts
from modules.module_02_backlinks.risk_outreach.repository import get_risk_repository
from modules.module_02_backlinks.unlinked.repository import get_unlinked_repository
from shared.crawler.store import get_store

FLAG_DECISIONS = {"approved", "dismissed"}
ACTION_TYPES = {"removal_review", "outreach_opportunity"}
ACTION_STATUSES = {"open", "done"}
MENTION_STAGES = {"open", "contacted", "replied", "linked", "dismissed"}
PROSPECT_STAGES = {"open", "contacted", "replied", "placed", "linked", "dismissed"}


class RiskOutreachService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_risk_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module02Error(
                "Module 02 tables are missing. Apply database/features/backlinks.sql."
            )
        self._ready = True

    async def scan(self, user_id: str | None, domain: str) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        if not tracked:
            raise Module02Error("Enter your domain, for example coffee.example")
        link_rows = await get_gap_repository().list_link_rows(user_id, tracked)
        if not link_rows:
            raise Module02Error(
                "No link intelligence rows for this domain yet. Run Backlink Intelligence recheck first."
            )
        store = get_store()
        links = await store.list_links()
        source_domains = sorted({str(row.get("source_domain") or "") for row in link_rows if row.get("source_domain")})
        strengths = {
            name: internal_strength(links, domain=name, metric="domain_strength")
            for name in source_domains
        }
        detected = detect_risk_flags(link_rows, strengths)
        created = []
        for flag in detected:
            created.append(await self.repo.upsert_flag(user_id=user_id, **flag))
        report = await self.report(user_id, tracked)
        report["scanned_links"] = len(link_rows)
        report["flags_found"] = len(detected)
        return report

    async def manual_flag(
        self,
        user_id: str | None,
        domain: str,
        source_url: str,
        target_url: str,
        notes: str | None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        if not tracked or not source_url.strip() or not target_url.strip():
            raise Module02Error("domain, source_url, and target_url are required")
        saved = await self.repo.upsert_flag(
            user_id=user_id,
            domain=tracked,
            source_url=source_url.strip(),
            target_url=target_url.strip(),
            flag_type="manual_review",
            signal_detail={"notes": notes} if notes else {},
        )
        return saved

    async def report(self, user_id: str | None, domain: str) -> dict[str, Any]:
        await self.ensure_ready()
        tracked = normalize_domain(domain)
        flags = await self.repo.list_flags(user_id, tracked)
        actions = await self.repo.list_actions(user_id, tracked)
        unlinked = get_unlinked_repository()
        mentions = [row for row in await unlinked.list_mentions(user_id, tracked) if row.get("status") != "dismissed"]
        prospects = await unlinked.list_prospects(user_id)
        return {
            "status": "ok",
            "domain": tracked,
            "flag_types": FLAG_TYPES,
            "flags": flags,
            "actions": actions,
            "mentions": mentions,
            "prospects": prospects,
            "pipelines": {
                "mentions": pipeline_counts(mentions, {"linked"}),
                "prospects": pipeline_counts(prospects, {"placed", "linked"}),
            },
            "summary": {
                "flags_pending": len([flag for flag in flags if flag.get("status") == "pending"]),
                "flags_approved": len([flag for flag in flags if flag.get("status") == "approved"]),
                "flags_dismissed": len([flag for flag in flags if flag.get("status") == "dismissed"]),
                "actions_open": len([action for action in actions if action.get("status") == "open"]),
                "actions_done": len([action for action in actions if action.get("status") == "done"]),
            },
            "disclaimer": (
                "A flagged link is not automatically harmful. Flags only queue a human review; "
                "removal or outreach cannot start without explicit approval, and even an approved "
                "review only creates a tracked suggestion. No automated action is ever taken."
            ),
        }

    async def decide(
        self,
        user_id: str | None,
        flag_id: str,
        decision: str,
        action_type: str | None,
        notes: str | None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        if decision not in FLAG_DECISIONS:
            raise Module02Error("decision must be approved or dismissed")
        flag = await self.repo.get_flag(flag_id)
        if not flag or str(flag.get("user_id")) != str(user_id):
            raise Module02Error("Flag not found")
        if flag.get("status") != "pending":
            raise Module02Error("This flag was already decided")
        if decision == "approved" and action_type not in ACTION_TYPES:
            raise Module02Error(
                "Approving a review needs an action_type: removal_review or outreach_opportunity"
            )
        updated = await self.repo.decide_flag(flag_id, status=decision, notes=notes)
        action = None
        if decision == "approved":
            action = await self.repo.add_action(
                user_id=user_id,
                domain=flag["domain"],
                flag_id=flag_id,
                action_type=action_type,
                source_url=flag.get("source_url"),
                target_url=flag.get("target_url"),
                notes=notes,
            )
        return {"flag": updated, "action": action}

    async def update_action(self, user_id: str | None, action_id: str, status: str, notes: str | None) -> dict[str, Any]:
        await self.ensure_ready()
        if status not in ACTION_STATUSES:
            raise Module02Error("status must be open or done")
        existing = await self.repo.get_action(action_id)
        if not existing or str(existing.get("user_id")) != str(user_id):
            raise Module02Error("Action not found")
        record = await self.repo.update_action(action_id, status=status, notes=notes)
        if not record:
            raise Module02Error("Action not found")
        return record

    async def move_outreach(
        self,
        user_id: str | None,
        kind: str,
        row_id: str,
        stage: str,
        notes: str | None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        unlinked = get_unlinked_repository()
        if kind == "mentions":
            if stage not in MENTION_STAGES:
                raise Module02Error("Mention stages: open, contacted, replied, linked, dismissed")
            existing = await unlinked.get_mention(row_id)
            if not existing or str(existing.get("user_id")) != str(user_id):
                raise Module02Error("Mention not found")
            record = await unlinked.update_mention(row_id, status=stage, notes=notes)
        elif kind == "prospects":
            if stage not in PROSPECT_STAGES:
                raise Module02Error("Prospect stages: open, contacted, replied, placed, linked, dismissed")
            existing = await unlinked.get_prospect(row_id)
            if not existing or str(existing.get("user_id")) != str(user_id):
                raise Module02Error("Prospect not found")
            record = await unlinked.update_prospect(row_id, status=stage, notes=notes)
        else:
            raise Module02Error("kind must be mentions or prospects")
        if not record:
            raise Module02Error("Outreach row not found")
        return record


_service: RiskOutreachService | None = None


def get_risk_service() -> RiskOutreachService:
    global _service
    if _service is None:
        _service = RiskOutreachService()
    return _service


def reset_risk_service() -> None:
    global _service
    _service = None
