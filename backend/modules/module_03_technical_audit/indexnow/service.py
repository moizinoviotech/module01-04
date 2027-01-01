"""AH-M08 IndexNow service.

Submission responses are recorded in their own table. Later observed indexing status
is recorded separately — the two are never mixed, because IndexNow does not guarantee
indexing.
"""
from __future__ import annotations

from typing import Any

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.indexnow.repository import get_indexnow_repository
from modules.module_03_technical_audit.indexnow.submit import check_key_file, submit_urls
from modules.module_02_backlinks.dr_ur.ratings import normalize_domain

OBSERVATION_SOURCES = {"manual_check", "crawler_seen", "authorized_import", "search_console_note"}
INDEXING_STATUSES = {"pending", "indexed", "not_indexed", "unknown"}


class IndexNowService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_indexnow_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module03Error(
                "Module 03 tables are missing. Apply the IndexNow migration."
            )
        self._ready = True

    async def submit(self, user_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        """Submit URLs to IndexNow and record the response (never the indexing outcome)."""
        await self.ensure_ready()
        host = normalize_domain(payload.get("host"))
        key = str(payload.get("key") or "").strip()
        action = str(payload.get("action") or "").strip().lower()
        urls = [str(item).strip() for item in payload.get("urls") or [] if str(item).strip()]
        if not host:
            raise Module03Error("A valid host is required")
        if action not in {"added", "updated", "deleted"}:
            raise Module03Error("action must be added, updated, or deleted")
        for url in urls:
            if normalize_domain(url) != host:
                raise Module03Error(f"URL host must match the submission host: {url}")

        key_check = None
        if payload.get("check_key_file", True):
            key_check = await check_key_file(host, key)
        result = await submit_urls(
            host,
            key,
            urls,
            action,
            key_location=payload.get("key_location"),
        )
        record = await self.repo.add_submission(
            user_id=user_id,
            host=host,
            action_type=action,
            urls=urls,
            engine=result.get("engine"),
            endpoint=result.get("endpoint"),
            http_status=result.get("http_status"),
            accepted=result.get("accepted"),
            response_body=result.get("response_body"),
            key_check=key_check,
        )
        return {
            "status": "ok",
            "submission": record,
            "disclaimer": (
                "IndexNow notifies participating search engines about URL changes. "
                "It does not guarantee indexing. The submission response is recorded here; "
                "any later indexing status is tracked separately."
            ),
        }

    async def observe(self, user_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
        """Record a later, separate observation of indexing status."""
        await self.ensure_ready()
        status = str(payload.get("indexing_status") or "pending").lower()
        source = str(payload.get("source") or "manual_check").lower()
        url = str(payload.get("url") or "").strip()
        if not url:
            raise Module03Error("url is required")
        if status not in INDEXING_STATUSES:
            raise Module03Error("indexing_status must be pending, indexed, not_indexed, or unknown")
        if source not in OBSERVATION_SOURCES:
            raise Module03Error("Unknown observation source")
        submission_id = payload.get("submission_id")
        if submission_id:
            submissions = await self.repo.list_submissions(user_id)
            if not any(str(row.get("id")) == str(submission_id) for row in submissions):
                raise Module03Error("Submission not found")
        return await self.repo.add_observation(
            user_id=user_id,
            submission_id=submission_id,
            url=url,
            indexing_status=status,
            source=source,
            note=payload.get("note"),
        )

    async def import_observations(self, user_id: str | None, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        await self.ensure_ready()
        if source not in OBSERVATION_SOURCES:
            raise Module03Error("Observation imports need an authorized source such as authorized_import")
        stored = []
        for row in rows:
            stored.append(
                await self.observe(
                    user_id,
                    {
                        "url": row.get("url"),
                        "indexing_status": row.get("indexing_status") or "indexed",
                        "source": "authorized_import",
                        "note": row.get("note"),
                    },
                )
            )
        return {"imported": len(stored), "observations": stored}

    async def report(self, user_id: str | None) -> dict[str, Any]:
        """Submissions and observations, linked by URL but stored separately."""
        await self.ensure_ready()
        submissions = await self.repo.list_submissions(user_id)
        observations = await self.repo.list_observations(user_id)
        by_url: dict[str, list[dict[str, Any]]] = {}
        for obs in observations:
            by_url.setdefault(str(obs.get("url")), []).append(obs)
        enriched = []
        for submission in submissions:
            seen = {}
            for url in submission.get("urls") or []:
                for obs in by_url.get(str(url), []):
                    seen[str(obs.get("indexing_status"))] = seen.get(str(obs.get("indexing_status")), 0) + 1
            enriched.append({**submission, "observed_indexing": seen or None})
        submitted_urls = {url for sub in submissions for url in sub.get("urls") or []}
        observed_only = [obs for obs in observations if str(obs.get("url")) not in submitted_urls]
        return {
            "status": "ok",
            "submissions": enriched,
            "observations": observations,
            "observed_only": observed_only,
            "summary": {
                "submissions": len(submissions),
                "accepted_submissions": len([s for s in submissions if s.get("accepted")]),
                "observations": len(observations),
                "urls_submitted": len(submitted_urls),
                "urls_observed_indexed": len({str(o.get("url")) for o in observations if o.get("indexing_status") == "indexed"}),
            },
            "disclaimer": (
                "Submission responses and observed indexing status are separate records. "
                "IndexNow speeds up notification; whether a URL gets indexed is decided by the "
                "search engine and is only known from later observation."
            ),
        }


_service: IndexNowService | None = None


def get_indexnow_service() -> IndexNowService:
    global _service
    if _service is None:
        _service = IndexNowService()
    return _service


def reset_indexnow_service() -> None:
    global _service
    _service = None
