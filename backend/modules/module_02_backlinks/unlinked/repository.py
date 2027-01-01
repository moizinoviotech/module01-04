"""Persistence for unlinked mentions and link prospects."""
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

__all__ = ["Module02Error", "get_unlinked_repository", "reset_unlinked_repository"]

_memory_mentions: dict[tuple[str, str, str], dict[str, Any]] = {}
_memory_prospects: dict[tuple[str, str, str], dict[str, Any]] = {}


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


class MemoryUnlinkedRepository:
    async def tables_ready(self) -> bool:
        return True

    async def upsert_mention(self, **fields: Any) -> dict[str, Any]:
        key = (str(fields.get("user_id")), fields["tracked_domain"], fields["page_url"])
        existing = _memory_mentions.get(key)
        record = existing or {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "brand": fields["brand"],
            "tracked_domain": fields["tracked_domain"],
            "page_url": fields["page_url"],
            "status": "open",
            "notes": None,
            "source": fields.get("source") or "crawler",
            "first_seen_at": _now(),
        }
        for name in ("page_domain", "page_title", "mention_in", "snippet", "last_seen_at"):
            if fields.get(name) is not None:
                record[name] = fields[name]
        record["last_seen_at"] = fields.get("last_seen_at") or _now()
        _memory_mentions[key] = record
        return deepcopy(record)

    async def list_mentions(self, user_id: str | None, tracked_domain: str | None = None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_mentions.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id))
            and (not tracked_domain or item.get("tracked_domain") == tracked_domain)
        ]
        rows.sort(key=lambda item: (str(item.get("tracked_domain") or ""), str(item.get("page_domain") or "")))
        return rows

    async def get_mention(self, mention_id: str) -> dict[str, Any] | None:
        for item in _memory_mentions.values():
            if str(item.get("id")) == str(mention_id):
                return deepcopy(item)
        return None

    async def update_mention(self, mention_id: str, **fields: Any) -> dict[str, Any] | None:
        for key, item in _memory_mentions.items():
            if str(item.get("id")) == str(mention_id):
                item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
                return deepcopy(item)
        return None

    async def upsert_prospect(self, **fields: Any) -> dict[str, Any]:
        key = (str(fields.get("user_id")), fields["competitor_domain"], fields["source_domain"])
        existing = _memory_prospects.get(key)
        record = existing or {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "competitor_domain": fields["competitor_domain"],
            "source_domain": fields["source_domain"],
            "status": "open",
            "notes": None,
            "source": fields.get("source") or "crawler",
            "first_seen_at": _now(),
        }
        for name in (
            "source_url", "source_title", "competitor_url", "anchor_text",
            "rel", "nofollow", "last_seen_at",
        ):
            if fields.get(name) is not None:
                record[name] = fields[name]
        record["last_seen_at"] = fields.get("last_seen_at") or _now()
        _memory_prospects[key] = record
        return deepcopy(record)

    async def list_prospects(self, user_id: str | None, competitor_domain: str | None = None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_prospects.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id))
            and (not competitor_domain or item.get("competitor_domain") == competitor_domain)
        ]
        rows.sort(key=lambda item: (str(item.get("competitor_domain") or ""), str(item.get("source_domain") or "")))
        return rows

    async def get_prospect(self, prospect_id: str) -> dict[str, Any] | None:
        for item in _memory_prospects.values():
            if str(item.get("id")) == str(prospect_id):
                return deepcopy(item)
        return None

    async def update_prospect(self, prospect_id: str, **fields: Any) -> dict[str, Any] | None:
        for key, item in _memory_prospects.items():
            if str(item.get("id")) == str(prospect_id):
                item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
                return deepcopy(item)
        return None


class PostgresUnlinkedRepository(MemoryUnlinkedRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.bl_unlinked_mentions')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def upsert_mention(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_unlinked_mentions (
                            user_id, brand, tracked_domain, page_url, page_domain, page_title,
                            mention_in, snippet, source
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                        ON CONFLICT (user_id, tracked_domain, page_url) DO UPDATE SET
                            page_domain = EXCLUDED.page_domain,
                            page_title = EXCLUDED.page_title,
                            mention_in = EXCLUDED.mention_in,
                            snippet = EXCLUDED.snippet,
                            last_seen_at = NOW()
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["brand"],
                            fields["tracked_domain"],
                            fields["page_url"],
                            fields.get("page_domain"),
                            fields.get("page_title"),
                            _json(fields.get("mention_in")),
                            fields.get("snippet"),
                            fields.get("source") or "crawler",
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

    async def list_mentions(self, user_id: str | None, tracked_domain: str | None = None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            clauses, params = [], []
            if user_id:
                clauses.append("user_id = %s")
                params.append(user_id)
            if tracked_domain:
                clauses.append("tracked_domain = %s")
                params.append(tracked_domain)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT * FROM bl_unlinked_mentions {where} ORDER BY tracked_domain, page_domain",
                        tuple(params),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_mention(self, mention_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_unlinked_mentions WHERE id = %s", (mention_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_mention(self, mention_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_unlinked_mentions
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes)
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), mention_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)

    async def upsert_prospect(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_link_prospects (
                            user_id, competitor_domain, source_domain, source_url, source_title,
                            competitor_url, anchor_text, rel, nofollow, source
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (user_id, competitor_domain, source_domain) DO UPDATE SET
                            source_url = EXCLUDED.source_url,
                            source_title = EXCLUDED.source_title,
                            competitor_url = EXCLUDED.competitor_url,
                            anchor_text = EXCLUDED.anchor_text,
                            rel = EXCLUDED.rel,
                            nofollow = EXCLUDED.nofollow,
                            last_seen_at = NOW()
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["competitor_domain"],
                            fields["source_domain"],
                            fields.get("source_url"),
                            fields.get("source_title"),
                            fields.get("competitor_url"),
                            fields.get("anchor_text"),
                            fields.get("rel"),
                            bool(fields.get("nofollow")),
                            fields.get("source") or "crawler",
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

    async def list_prospects(self, user_id: str | None, competitor_domain: str | None = None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            clauses, params = [], []
            if user_id:
                clauses.append("user_id = %s")
                params.append(user_id)
            if competitor_domain:
                clauses.append("competitor_domain = %s")
                params.append(competitor_domain)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT * FROM bl_link_prospects {where} ORDER BY competitor_domain, source_domain",
                        tuple(params),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_prospect(self, prospect_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_link_prospects WHERE id = %s", (prospect_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_prospect(self, prospect_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_link_prospects
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes)
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), prospect_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)


def _json(value: Any) -> str:
    import json

    return json.dumps(value if value is not None else [])


_repo: MemoryUnlinkedRepository | PostgresUnlinkedRepository | None = None


def get_unlinked_repository() -> MemoryUnlinkedRepository | PostgresUnlinkedRepository:
    global _repo
    if _repo is None:
        _repo = MemoryUnlinkedRepository() if memory_store_enabled() else PostgresUnlinkedRepository()
    return _repo


def reset_unlinked_repository() -> None:
    global _repo
    _memory_mentions.clear()
    _memory_prospects.clear()
    _repo = None
