"""AH-M03 Bot Analytics service: ingest, verify, and group bot requests."""
from __future__ import annotations

from typing import Any

from modules.module_03_technical_audit.bot_analytics.bots import KNOWN_BOTS
from modules.module_03_technical_audit.bot_analytics.capture import capture_enabled
from modules.module_03_technical_audit.bot_analytics.ip_ranges import ensure_ip_ranges, range_report
from modules.module_03_technical_audit.bot_analytics.logs import parse_access_log
from modules.module_03_technical_audit.bot_analytics.repository import (
    Module03Error,
    get_bot_repository,
)
from modules.module_03_technical_audit.bot_analytics.verify import verify_request

IMPORT_SOURCES = {"authorized_import", "server_logs", "cdn_logs", "manual_review"}
_KIND_BY_NAME = {str(bot["name"]): str(bot["kind"]) for bot in KNOWN_BOTS.values()}


class BotAnalyticsService:
    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_bot_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise Module03Error(
                "Module 03 tables are missing. Apply the bot analytics migration."
            )
        await ensure_ip_ranges()
        self._ready = True

    async def ingest(self, user_id: str | None, rows: list[dict[str, Any]]) -> dict[str, Any]:
        """Verify and store live request rows."""
        await self.ensure_ready()
        return await self._process(user_id, rows, "ingest")

    async def ingest_captured(self, user_id: str | None, row: dict[str, Any]) -> dict[str, Any]:
        """Store one request captured from the connected server."""
        await self.ensure_ready()
        return await self._process(user_id, [row], "live_server")

    async def import_rows(
        self,
        user_id: str | None,
        rows: list[dict[str, Any]] | None,
        source: str,
        log_text: str | None = None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        if source not in IMPORT_SOURCES:
            raise Module03Error(
                "Bot log imports need an authorized source such as server_logs."
            )
        parsed = list(rows or [])
        if log_text:
            try:
                parsed.extend(parse_access_log(log_text))
            except ValueError as exc:
                raise Module03Error(str(exc)) from exc
        if not parsed:
            raise Module03Error("Import needs request rows or access-log text.")
        return await self._process(user_id, parsed, source)

    async def _process(self, user_id: str | None, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        payloads = []
        for row in rows:
            ip = str(row.get("ip") or "").strip()
            if not ip:
                raise Module03Error("Each row needs an ip")
            verification = await verify_request(ip, str(row.get("user_agent") or ""))
            requested_at = row.get("requested_at")
            if requested_at == "":
                requested_at = None
            status = row.get("status")
            payloads.append(
                {
                    "user_id": user_id,
                    "ip": ip,
                    "user_agent": str(row.get("user_agent") or ""),
                    "claimed_bot": verification["claimed_bot"],
                    "verified_bot": verification["verified_bot"],
                    "verification_status": verification["group"],
                    "verification_reason": verification["reason"],
                    "ptr_hostname": verification["ptr_hostname"],
                    "provider": verification.get("provider"),
                    "verification_method": verification.get("verification_method"),
                    "dns_status": verification.get("dns_status"),
                    "ip_range_status": verification.get("ip_range_status"),
                    "matched_cidr": verification.get("matched_cidr"),
                    "ip_range_source": verification.get("ip_range_source"),
                    "ip_range_refreshed_at": verification.get("ip_range_refreshed_at") or None,
                    "url": str(row.get("url") or ""),
                    "method": row.get("method"),
                    "status_code": status,
                    "requested_at": requested_at,
                    "source": source,
                }
            )
        flat = await self.repo.add_requests(payloads)
        return {
            "status": "ok",
            "stored": len(flat),
            "verified": len([row for row in flat if row["verification_status"] == "verified"]),
            "unverified": len([row for row in flat if row["verification_status"] == "unverified"]),
            "spoofed": len([row for row in flat if row["verification_status"] == "spoofed"]),
            "disclaimer": (
                "Bot identity uses reverse DNS, forward confirmation, and official IP ranges when published. "
                "A request that only claims a bot name is never trusted."
            ),
        }

    async def report(self, user_id: str | None) -> dict[str, Any]:
        """Verified crawlers and unverified requests in clearly separate groups."""
        await self.ensure_ready()
        rows = await self.repo.list_requests(user_id)
        verified: dict[str, dict[str, Any]] = {}
        unverified: dict[str, dict[str, Any]] = {}
        spoofed: dict[str, dict[str, Any]] = {}
        sources: dict[str, int] = {}
        for row in rows:
            source = str(row.get("source") or "ingest")
            sources[source] = sources.get(source, 0) + 1
            status = str(row.get("verification_status") or "unverified")
            if status == "verified":
                name = str(row.get("verified_bot"))
                bucket = verified.setdefault(
                    name,
                    {
                        "bot": name,
                        "kind": _KIND_BY_NAME.get(name),
                        "provider": row.get("provider"),
                        "visits": 0,
                        "urls": set(),
                        "ips": set(),
                        "last_seen": None,
                        "evidence": [],
                    },
                )
            elif status == "spoofed":
                key = str(row.get("claimed_bot") or "Unclaimed / unknown")
                bucket = spoofed.setdefault(
                    key,
                    {
                        "claimed_as": key,
                        "provider": row.get("provider"),
                        "visits": 0,
                        "urls": set(),
                        "ips": set(),
                        "last_seen": None,
                        "reasons": set(),
                        "sample_user_agent": None,
                        "evidence": [],
                    },
                )
            else:
                key = str(row.get("claimed_bot") or "Unclaimed / unknown")
                bucket = unverified.setdefault(
                    key,
                    {
                        "claimed_as": key,
                        "provider": row.get("provider"),
                        "visits": 0,
                        "urls": set(),
                        "ips": set(),
                        "last_seen": None,
                        "reasons": set(),
                        "sample_user_agent": None,
                        "evidence": [],
                    },
                )
            reason = str(row.get("verification_reason") or "")
            bucket["visits"] += 1
            if row.get("url"):
                bucket["urls"].add(str(row.get("url")))
            if row.get("ip"):
                bucket["ips"].add(str(row.get("ip")))
            seen = str(row.get("requested_at") or "")
            if seen and (not bucket["last_seen"] or seen > bucket["last_seen"]):
                bucket["last_seen"] = seen
            evidence = {
                "ip": row.get("ip"),
                "ptr": row.get("ptr_hostname"),
                "url": row.get("url"),
                "dns_status": row.get("dns_status"),
                "ip_range_status": row.get("ip_range_status"),
                "matched_cidr": row.get("matched_cidr"),
                "method": row.get("verification_method"),
                "provider": row.get("provider"),
                "ip_range_source": row.get("ip_range_source"),
                "ip_range_refreshed_at": row.get("ip_range_refreshed_at"),
            }
            if status == "verified":
                if len(bucket["evidence"]) < 3:
                    bucket["evidence"].append(evidence)
            else:
                bucket["reasons"].add(reason)
                if len(bucket["evidence"]) < 3:
                    bucket["evidence"].append(evidence)
                if not bucket["sample_user_agent"] and row.get("user_agent"):
                    bucket["sample_user_agent"] = str(row.get("user_agent"))[:200]

        verified_rows = []
        for name, bucket in sorted(verified.items(), key=lambda kv: -kv[1]["visits"]):
            verified_rows.append(
                {
                    "bot": name,
                    "kind": bucket["kind"],
                    "provider": bucket.get("provider"),
                    "visits": bucket["visits"],
                    "unique_urls": len(bucket["urls"]),
                    "ips": len(bucket["ips"]),
                    "last_seen": bucket["last_seen"],
                    "evidence": bucket["evidence"],
                    "top_urls": sorted(bucket["urls"])[:10],
                }
            )
        unverified_rows = []
        for name, bucket in sorted(unverified.items(), key=lambda kv: -kv[1]["visits"]):
            unverified_rows.append(
                {
                    "claimed_as": name,
                    "provider": bucket.get("provider"),
                    "visits": bucket["visits"],
                    "unique_urls": len(bucket["urls"]),
                    "ips": len(bucket["ips"]),
                    "last_seen": bucket["last_seen"],
                    "reasons": sorted(bucket["reasons"]),
                    "sample_user_agent": bucket["sample_user_agent"],
                    "top_urls": sorted(bucket["urls"])[:10],
                    "evidence": bucket["evidence"],
                }
            )
        spoofed_rows = []
        for name, bucket in sorted(spoofed.items(), key=lambda kv: -kv[1]["visits"]):
            spoofed_rows.append(
                {
                    "claimed_as": name,
                    "provider": bucket.get("provider"),
                    "visits": bucket["visits"],
                    "unique_urls": len(bucket["urls"]),
                    "ips": len(bucket["ips"]),
                    "last_seen": bucket["last_seen"],
                    "reasons": sorted(bucket["reasons"]),
                    "sample_user_agent": bucket["sample_user_agent"],
                    "top_urls": sorted(bucket["urls"])[:10],
                    "evidence": bucket["evidence"],
                }
            )
        return {
            "status": "ok",
            "total_requests": len(rows),
            "verified_group": verified_rows,
            "unverified_group": unverified_rows,
            "spoofed_group": spoofed_rows,
            "ip_ranges": range_report(),
            "summary": {
                "verified_requests": sum(row["visits"] for row in verified_rows),
                "unverified_requests": sum(row["visits"] for row in unverified_rows),
                "spoofed_requests": sum(row["visits"] for row in spoofed_rows),
                "verified_bots": len(verified_rows),
                "unverified_groups": len(unverified_rows),
                "spoofed_groups": len(spoofed_rows),
                "search_bots": len([row for row in verified_rows if row["kind"] == "search"]),
                "ai_bots": len([row for row in verified_rows if row["kind"] == "ai"]),
            },
            "connected": {
                "live_capture": capture_enabled(),
                "sources": sources,
            },
            "disclaimer": (
                "Never trust a name alone. Verified requests have reverse-DNS confirmation "
                "and/or a match in the publisher's official IP ranges. Spoofed requests have "
                "contradictory reverse-DNS evidence. Missing range data stays unverified."
            ),
        }


_service: BotAnalyticsService | None = None


def get_bot_service() -> BotAnalyticsService:
    global _service
    if _service is None:
        _service = BotAnalyticsService()
    return _service


def reset_bot_service() -> None:
    global _service
    _service = None
