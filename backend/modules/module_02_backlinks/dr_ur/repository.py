"""Persistence for licensed DR/UR observations."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from shared.crawler.store import memory_store_enabled
from shared.database.connection import connect_sync

_memory: dict[str, dict[str, Any]] = {}


class Module02Error(RuntimeError):
    """Raised when Module 02 backlinks work fails."""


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
    return value


class MemoryRatingRepository:
    async def tables_ready(self) -> bool:
        return True

    async def save_observation(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        if not record.get("observed_at"):
            record["observed_at"] = _now()
        _memory[record["id"]] = record
        return deepcopy(record)

    async def latest_observation(self, target_type: str, target: str, metric: str) -> dict[str, Any] | None:
        matches = [
            item
            for item in _memory.values()
            if item.get("target_type") == target_type
            and item.get("target") == target
            and item.get("metric") == metric
        ]
        if not matches:
            return None
        matches.sort(key=lambda item: str(item.get("observed_at") or ""), reverse=True)
        return deepcopy(matches[0])

    async def list_observations(
        self,
        target_type: str,
        target: str,
        metric: str,
        *,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        matches = [
            item
            for item in _memory.values()
            if item.get("target_type") == target_type
            and item.get("target") == target
            and item.get("metric") == metric
        ]
        matches.sort(key=lambda item: str(item.get("observed_at") or ""), reverse=True)
        cap = max(1, min(int(limit or 20), 50))
        return deepcopy(matches[:cap])


class PostgresRatingRepository:
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.bl_rating_observations')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def save_observation(self, **fields: Any) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO bl_rating_observations (
                            target_type, target, metric, score, status, provider, scale,
                            licensed, source, observed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, NOW()))
                        RETURNING *
                        """,
                        (
                            fields["target_type"],
                            fields["target"],
                            fields["metric"],
                            fields.get("score"),
                            fields.get("status") or "unavailable",
                            fields.get("provider"),
                            fields.get("scale") or "0-100",
                            bool(fields.get("licensed")),
                            fields["source"],
                            fields.get("observed_at"),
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

    async def latest_observation(self, target_type: str, target: str, metric: str) -> dict[str, Any] | None:
        def _load() -> dict[str, Any] | None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT * FROM bl_rating_observations
                        WHERE target_type = %s AND target = %s AND metric = %s
                        ORDER BY observed_at DESC
                        LIMIT 1
                        """,
                        (target_type, target, metric),
                    )
                    row = cur.fetchone()
                conn.commit()
                return _serialize(row) if row else None
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def list_observations(
        self,
        target_type: str,
        target: str,
        metric: str,
        *,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT * FROM bl_rating_observations
                        WHERE target_type = %s AND target = %s AND metric = %s
                        ORDER BY observed_at DESC
                        LIMIT %s
                        """,
                        (target_type, target, metric, max(1, min(int(limit or 20), 50))),
                    )
                    rows = cur.fetchall() or []
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)


_repo: MemoryRatingRepository | PostgresRatingRepository | None = None


def get_rating_repository() -> MemoryRatingRepository | PostgresRatingRepository:
    global _repo
    if _repo is None:
        _repo = MemoryRatingRepository() if memory_store_enabled() else PostgresRatingRepository()
    return _repo


def reset_rating_repository() -> None:
    global _repo
    _memory.clear()
    _repo = None
