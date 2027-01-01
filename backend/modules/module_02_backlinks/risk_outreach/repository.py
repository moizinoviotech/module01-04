"""Persistence for risk flags, review decisions, and outreach actions."""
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

__all__ = ["Module02Error", "get_risk_repository", "reset_risk_repository"]

_memory_flags: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
_memory_actions: dict[str, dict[str, Any]] = {}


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

    return json.dumps(value if value is not None else {})


class MemoryRiskRepository:
    async def tables_ready(self) -> bool:
        return True

    async def upsert_flag(self, **fields: Any) -> dict[str, Any]:
        key = (
            str(fields.get("user_id")),
            fields["domain"],
            fields["source_url"],
            fields["target_url"],
            fields["flag_type"],
        )
        existing = _memory_flags.get(key)
        if existing:
            return deepcopy(existing)  # never resurrect a decided flag
        record = {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "domain": fields["domain"],
            "source_url": fields["source_url"],
            "target_url": fields["target_url"],
            "flag_type": fields["flag_type"],
            "signal_detail": fields.get("signal_detail") or {},
            "status": "pending",
            "notes": None,
            "created_at": _now(),
        }
        _memory_flags[key] = record
        return deepcopy(record)

    async def list_flags(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_flags.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id)) and item.get("domain") == domain
        ]
        rows.sort(key=lambda item: (str(item.get("status") or ""), str(item.get("created_at") or "")))
        return rows

    async def get_flag(self, flag_id: str) -> dict[str, Any] | None:
        for item in _memory_flags.values():
            if str(item.get("id")) == str(flag_id):
                return deepcopy(item)
        return None

    async def decide_flag(self, flag_id: str, **fields: Any) -> dict[str, Any] | None:
        for item in _memory_flags.values():
            if str(item.get("id")) == str(flag_id):
                item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
                item["decided_at"] = _now()
                return deepcopy(item)
        return None

    async def add_action(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), "status": "open", "notes": None, **fields}
        _memory_actions[record["id"]] = record
        return deepcopy(record)

    async def list_actions(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_actions.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id)) and item.get("domain") == domain
        ]
        rows.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return rows

    async def get_action(self, action_id: str) -> dict[str, Any] | None:
        item = _memory_actions.get(str(action_id))
        return deepcopy(item) if item else None

    async def update_action(self, action_id: str, **fields: Any) -> dict[str, Any] | None:
        item = _memory_actions.get(str(action_id))
        if not item:
            return None
        item.update({name: value for name, value in fields.items() if value is not None or name == "notes"})
        return deepcopy(item)


class PostgresRiskRepository(MemoryRiskRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.bl_risk_flags')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def upsert_flag(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_risk_flags (
                            user_id, domain, source_url, target_url, flag_type, signal_detail
                        ) VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                        ON CONFLICT (user_id, domain, source_url, target_url, flag_type) DO NOTHING
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["domain"],
                            fields["source_url"],
                            fields["target_url"],
                            fields["flag_type"],
                            _json(fields.get("signal_detail")),
                        ),
                    )
                    row = cur.fetchone()
                    if not row:
                        cur.execute(
                            """
                            SELECT * FROM bl_risk_flags
                            WHERE user_id IS NOT DISTINCT FROM %s AND domain = %s
                              AND source_url = %s AND target_url = %s AND flag_type = %s
                            """,
                            (
                                fields.get("user_id"),
                                fields["domain"],
                                fields["source_url"],
                                fields["target_url"],
                                fields["flag_type"],
                            ),
                        )
                        row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else _serialize(fields)
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert)

    async def list_flags(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM bl_risk_flags WHERE user_id = %s AND domain = %s ORDER BY status, created_at",
                        (user_id, domain),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_flag(self, flag_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_risk_flags WHERE id = %s", (flag_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def decide_flag(self, flag_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_risk_flags
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes),
                            decided_at = NOW()
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), flag_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)

    async def add_action(self, **fields: Any) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_review_actions (
                            user_id, domain, flag_id, action_type, source_url, target_url, notes
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["domain"],
                            fields.get("flag_id"),
                            fields["action_type"],
                            fields.get("source_url"),
                            fields.get("target_url"),
                            fields.get("notes"),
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

    async def list_actions(self, user_id: str | None, domain: str) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM bl_review_actions WHERE user_id = %s AND domain = %s ORDER BY created_at DESC",
                        (user_id, domain),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_action(self, action_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM bl_review_actions WHERE id = %s", (action_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_action(self, action_id: str, **fields: Any) -> dict[str, Any] | None:
        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE bl_review_actions
                        SET status = COALESCE(%s, status),
                            notes = COALESCE(%s, notes)
                        WHERE id = %s
                        RETURNING *
                        """,
                        (fields.get("status"), fields.get("notes"), action_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)


_repo: MemoryRiskRepository | PostgresRiskRepository | None = None


def get_risk_repository() -> MemoryRiskRepository | PostgresRiskRepository:
    global _repo
    if _repo is None:
        _repo = MemoryRiskRepository() if memory_store_enabled() else PostgresRiskRepository()
    return _repo


def reset_risk_repository() -> None:
    global _repo
    _memory_flags.clear()
    _memory_actions.clear()
    _repo = None
