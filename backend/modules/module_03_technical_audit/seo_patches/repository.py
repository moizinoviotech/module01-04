"""Persistence for SEO patches."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from shared.crawler.store import memory_store_enabled
from shared.database.connection import connect_sync

__all__ = ["Module03Error", "get_patch_repository", "reset_patch_repository"]

_memory_patches: dict[tuple[str, str, str], dict[str, Any]] = {}


def _id() -> str:
    return str(uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _serialize(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_serialize(item) for item in value]
    return value


class MemoryPatchRepository:
    async def tables_ready(self) -> bool:
        return True

    async def upsert_patch(self, **fields: Any) -> dict[str, Any]:
        key = (str(fields.get("user_id")), fields["page_url"], fields["field"])
        existing = _memory_patches.get(key)
        if existing and existing.get("status") in ("suggested", "approved", "applied"):
            return deepcopy(existing), False  # never duplicate an open patch
        record = {
            "id": _id(),
            "user_id": fields.get("user_id"),
            "page_url": fields["page_url"],
            "page_title": fields.get("page_title"),
            "field": fields["field"],
            "current_value": fields.get("current_value") or "",
            "proposed_value": fields.get("proposed_value") or "",
            "previous_value": None,
            "status": "suggested",
            "reason": fields.get("reason") or "manual",
            "notes": None,
            "suggested_at": _now(),
        }
        _memory_patches[key] = record
        return deepcopy(record), True

    async def list_patches(self, user_id: str | None, status: str | None = None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_patches.values()
            if (user_id is None or str(item.get("user_id")) == str(user_id))
            and (not status or item.get("status") == status)
        ]
        rows.sort(key=lambda item: (str(item.get("page_url") or ""), str(item.get("field") or "")))
        return rows

    async def get_patch(self, patch_id: str) -> dict[str, Any] | None:
        for item in _memory_patches.values():
            if str(item.get("id")) == str(patch_id):
                return deepcopy(item)
        return None

    async def update_patch(self, patch_id: str, **fields: Any) -> dict[str, Any] | None:
        for item in _memory_patches.values():
            if str(item.get("id")) == str(patch_id):
                for name, value in fields.items():
                    if value is not None or name == "notes":
                        item[name] = value
                item["updated_at"] = _now()
                return deepcopy(item)
        return None


class PostgresPatchRepository(MemoryPatchRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.ta_seo_patches')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def upsert_patch(self, **fields: Any) -> dict[str, Any]:
        def _upsert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ta_seo_patches (
                            user_id, page_url, page_title, field, current_value, proposed_value, reason
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (user_id, page_url, field) DO NOTHING
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["page_url"],
                            fields.get("page_title"),
                            fields["field"],
                            fields.get("current_value") or "",
                            fields.get("proposed_value") or "",
                            fields.get("reason") or "manual",
                        ),
                    )
                    row = cur.fetchone()
                    created = row is not None
                    if not row:
                        cur.execute(
                            """
                            SELECT * FROM ta_seo_patches
                            WHERE user_id IS NOT DISTINCT FROM %s AND page_url = %s AND field = %s
                            """,
                            (fields.get("user_id"), fields["page_url"], fields["field"]),
                        )
                        row = cur.fetchone()
                conn.commit()
                return (_serialize(row) if row else _serialize(fields)), created
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_upsert)

    async def list_patches(self, user_id: str | None, status: str | None = None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            clauses, params = ["user_id = %s"], [user_id]
            if status:
                clauses.append("status = %s")
                params.append(status)
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT * FROM ta_seo_patches WHERE {' AND '.join(clauses)} ORDER BY page_url, field",
                        tuple(params),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def get_patch(self, patch_id: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM ta_seo_patches WHERE id = %s", (patch_id,))
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def update_patch(self, patch_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = (
            "status", "previous_value", "current_value", "notes",
            "suggested_at", "decided_at", "applied_at", "rolled_back_at",
        )
        sets = []
        params = []
        for name in allowed:
            if name in fields:
                sets.append(f"{name} = %s")
                params.append(fields[name])
        if not sets:
            return await self.get_patch(patch_id)

        def _update() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"UPDATE ta_seo_patches SET {', '.join(sets)}, updated_at = NOW() WHERE id = %s RETURNING *",
                        (*params, patch_id),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_update)


_repo: MemoryPatchRepository | PostgresPatchRepository | None = None


def get_patch_repository() -> MemoryPatchRepository | PostgresPatchRepository:
    global _repo
    if _repo is None:
        _repo = MemoryPatchRepository() if memory_store_enabled() else PostgresPatchRepository()
    return _repo


def reset_patch_repository() -> None:
    global _repo, _memory_patches
    _memory_patches = {}
    _repo = None
