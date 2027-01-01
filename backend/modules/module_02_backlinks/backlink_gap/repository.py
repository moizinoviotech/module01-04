"""Persistence for backlink intelligence rows and content gaps."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from modules.module_02_backlinks.dr_ur.repository import Module02Error
from shared.crawler.store import memory_store_enabled
from shared.database.connection import connect_sync

__all__ = ["Module02Error", "get_gap_repository", "reset_gap_repository"]

_memory_links: dict[tuple[str, str, str, str], dict[str, Any]] = {}
_memory_gaps: dict[tuple[str, str, str, str], dict[str, Any]] = {}
_memory_runs: list[dict[str, Any]] = []


def _id() -> str:
    return str(uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_serialize(item) for item in value]
    return value


def _json(value: Any) -> str:
    import json

    return json.dumps(value if value is not None else [])


class MemoryGapRepository:
    async def tables_ready(self) -> bool:
        return True

    async def upsert_link_row(self, **fields: Any) -> dict[str, Any]:
        key = (
            str(fields.get("user_id")),
            fields["domain"],
            fields["source_url"],
            fields["target_url"],
        )
        existing = _memory_links.get(key)
        record = existing or {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "domain": fields["domain"],
            "source_url": fields["source_url"],
            "target_url": fields["target_url"],
            "first_seen_at": _now(),
            "notes": None,
        }
        for name in (
            "source_domain", "target_domain", "scope", "link_type", "rel",
            "anchor_text", "status", "broken_reasons", "target_status", "notes",
        ):
            if fields.get(name) is not None:
                record[name] = fields[name]
        record["last_seen_at"] = fields.get("last_seen_at") or _now()
        _memory_links[key] = record
        return deepcopy(record)

    async def upsert_link_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        stored = []
        for fields in rows:
            stored.append(await self.upsert_link_row(**fields))
        return stored

    async def upsert_gap_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        stored = []
        for fields in rows:
            stored.append(await self.upsert_gap(**fields))
        return stored

    async def list_link_rows(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_links.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id)) and item.get("domain") == domain
        ]
        rows.sort(key=lambda item: (str(item.get("status") or ""), str(item.get("source_url") or "")))
        return rows

    async def get_link_row(self, row_id: str) -> dict[str, Any] | None:
        for item in _memory_links.values():
            if str(item.get("id")) == str(row_id):
                return deepcopy(item)
        return None

    async def update_link_row(self, row_id: str, **fields: Any) -> dict[str, Any] | None:
        for item in _memory_links.values():
            if str(item.get("id")) == str(row_id):
                item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
                return deepcopy(item)
        return None

    async def upsert_gap(self, **fields: Any) -> dict[str, Any]:
        key = (
            str(fields.get("user_id")),
            fields["domain"],
            fields["competitor_domain"],
            fields["keyword"],
        )
        existing = _memory_gaps.get(key)
        record = existing or {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "domain": fields["domain"],
            "competitor_domain": fields["competitor_domain"],
            "keyword": fields["keyword"],
            "status": "open",
            "notes": None,
            "first_seen_at": _now(),
        }
        for name in ("occurrences", "sources", "notes"):
            if fields.get(name) is not None:
                record[name] = fields[name]
        record["last_seen_at"] = _now()
        _memory_gaps[key] = record
        return deepcopy(record)

    async def list_gaps(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_gaps.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id)) and item.get("domain") == domain
        ]
        rows.sort(key=lambda item: (str(item.get("competitor_domain") or ""), -(item.get("occurrences") or 0), str(item.get("keyword") or "")))
        return rows

    async def get_gap(self, gap_id: str) -> dict[str, Any] | None:
        for item in _memory_gaps.values():
            if str(item.get("id")) == str(gap_id):
                return deepcopy(item)
        return None

    async def update_gap(self, gap_id: str, **fields: Any) -> dict[str, Any] | None:
        for item in _memory_gaps.values():
            if str(item.get("id")) == str(gap_id):
                item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
                return deepcopy(item)
        return None

    async def add_run(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        _memory_runs.append(record)
        return deepcopy(record)

    async def list_runs(self, user_id: str | None, domain: str, limit: int = 10) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_runs
            if (user_id is None or str(item.get("user_id")) == str(user_id)) and item.get("domain") == domain
        ]
        rows.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return rows[:limit]


class PostgresGapRepository(MemoryGapRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.bl_link_intelligence')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def upsert_link_row(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_link_intelligence (
                            user_id, domain, source_url, target_url, source_domain, target_domain,
                            scope, link_type, rel, anchor_text, status, broken_reasons, target_status
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (user_id, domain, source_url, target_url) DO UPDATE SET
                            source_domain = EXCLUDED.source_domain,
                            target_domain = EXCLUDED.target_domain,
                            scope = EXCLUDED.scope,
                            link_type = EXCLUDED.link_type,
                            rel = EXCLUDED.rel,
                            anchor_text = EXCLUDED.anchor_text,
                            status = EXCLUDED.status,
                            broken_reasons = EXCLUDED.broken_reasons,
                            target_status = EXCLUDED.target_status,
                            last_seen_at = NOW()
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["domain"],
                            fields["source_url"],
                            fields["target_url"],
                            fields.get("source_domain"),
                            fields.get("target_domain"),
                            fields.get("scope"),
                            fields.get("link_type"),
                            fields.get("rel"),
                            fields.get("anchor_text"),
                            fields.get("status") or "active",
                            _json(fields.get("broken_reasons")),
                            fields.get("target_status"),
                        ),
                    )
                    row = cur.fetchone() or fields
                conn.commit()
                return _serialize(row)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert)

    async def upsert_link_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []

        def _upsert_all() -> list[dict[str, Any]]:
            import json as _json

            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.executemany(
                        """
                        INSERT INTO bl_link_intelligence (
                            user_id, domain, source_url, target_url, source_domain, target_domain,
                            scope, link_type, rel, anchor_text, status, broken_reasons, target_status
                        ) VALUES (%(user_id)s, %(domain)s, %(source_url)s, %(target_url)s, %(source_domain)s,
                                  %(target_domain)s, %(scope)s, %(link_type)s, %(rel)s, %(anchor_text)s,
                                  %(status)s, %(broken_reasons)s::jsonb, %(target_status)s)
                        ON CONFLICT (user_id, domain, source_url, target_url) DO UPDATE SET
                            source_domain = EXCLUDED.source_domain,
                            target_domain = EXCLUDED.target_domain,
                            scope = EXCLUDED.scope,
                            link_type = EXCLUDED.link_type,
                            rel = EXCLUDED.rel,
                            anchor_text = EXCLUDED.anchor_text,
                            status = EXCLUDED.status,
                            broken_reasons = EXCLUDED.broken_reasons,
                            target_status = EXCLUDED.target_status,
                            last_seen_at = NOW()
                        """,
                        [
                            {
                                **fields,
                                "broken_reasons": _json.dumps(fields.get("broken_reasons") or []),
                            }
                            for fields in rows
                        ],
                    )
                conn.commit()
                return [_serialize(fields) for fields in rows]
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert_all)

    async def upsert_gap_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []

        def _upsert_all() -> list[dict[str, Any]]:
            import json as _json

            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.executemany(
                        """
                        INSERT INTO bl_content_gaps (
                            user_id, domain, competitor_domain, keyword, occurrences, sources
                        ) VALUES (%(user_id)s, %(domain)s, %(competitor_domain)s, %(keyword)s,
                                  %(occurrences)s, %(sources)s::jsonb)
                        ON CONFLICT (user_id, domain, competitor_domain, keyword) DO UPDATE SET
                            occurrences = EXCLUDED.occurrences,
                            sources = EXCLUDED.sources,
                            last_seen_at = NOW()
                        """,
                        [
                            {
                                **fields,
                                "sources": _json.dumps(fields.get("sources") or []),
                            }
                            for fields in rows
                        ],
                    )
                conn.commit()
                return [_serialize(fields) for fields in rows]
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert_all)

    async def list_link_rows(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM bl_link_intelligence WHERE user_id = %s AND domain = %s ORDER BY status, source_url",
                        (user_id, domain),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_link_row(self, row_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_link_intelligence WHERE id = %s", (row_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_link_row(self, row_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_link_intelligence
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes)
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), row_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)

    async def upsert_gap(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_content_gaps (
                            user_id, domain, competitor_domain, keyword, occurrences, sources
                        ) VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                        ON CONFLICT (user_id, domain, competitor_domain, keyword) DO UPDATE SET
                            occurrences = EXCLUDED.occurrences,
                            sources = EXCLUDED.sources,
                            last_seen_at = NOW()
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["domain"],
                            fields["competitor_domain"],
                            fields["keyword"],
                            fields.get("occurrences") or 1,
                            _json(fields.get("sources")),
                        ),
                    )
                    row = cur.fetchone() or fields
                conn.commit()
                return _serialize(row)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert)

    async def list_gaps(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM bl_content_gaps WHERE user_id = %s AND domain = %s ORDER BY competitor_domain, occurrences DESC, keyword",
                        (user_id, domain),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_gap(self, gap_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_content_gaps WHERE id = %s", (gap_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_gap(self, gap_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_content_gaps
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes)
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), gap_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)

    async def add_run(self, **fields: Any) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_gap_runs (
                            user_id, domain, new_count, lost_count, broken_count, gap_count, competitors
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["domain"],
                            fields.get("new_count") or 0,
                            fields.get("lost_count") or 0,
                            fields.get("broken_count") or 0,
                            fields.get("gap_count") or 0,
                            _json(fields.get("competitors")),
                        ),
                    )
                    row = cur.fetchone() or fields
                conn.commit()
                return _serialize(row)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_insert)

    async def list_runs(self, user_id: str | None, domain: str, limit: int = 10) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM bl_gap_runs WHERE user_id = %s AND domain = %s ORDER BY created_at DESC LIMIT %s",
                        (user_id, domain, limit),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)


_repo: MemoryGapRepository | PostgresGapRepository | None = None


def get_gap_repository() -> MemoryGapRepository | PostgresGapRepository:
    global _repo
    if _repo is None:
        _repo = MemoryGapRepository() if memory_store_enabled() else PostgresGapRepository()
    return _repo


def reset_gap_repository() -> None:
    global _repo
    _memory_links.clear()
    _memory_gaps.clear()
    _memory_runs.clear()
    _repo = None
