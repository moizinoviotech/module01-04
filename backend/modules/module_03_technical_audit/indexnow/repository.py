"""Persistence for IndexNow submissions and separate indexing observations."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from shared.crawler.store import memory_store_enabled
from shared.database.connection import connect_sync

__all__ = ["Module03Error", "get_indexnow_repository", "reset_indexnow_repository"]

_memory_submissions: list[dict[str, Any]] = []
_memory_observations: list[dict[str, Any]] = []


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


def _json(value: Any) -> str:
    import json

    return json.dumps(value if value is not None else [])


class MemoryIndexNowRepository:
    async def tables_ready(self) -> bool:
        return True

    async def add_submission(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        _memory_submissions.append(record)
        return deepcopy(record)

    async def list_submissions(self, user_id: str | None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_submissions
            if user_id is None or str(item.get("user_id")) == str(user_id)
        ]
        rows.sort(key=lambda item: str(item.get("submitted_at") or ""), reverse=True)
        return rows

    async def add_observation(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        _memory_observations.append(record)
        return deepcopy(record)

    async def list_observations(self, user_id: str | None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_observations
            if user_id is None or str(item.get("user_id")) == str(user_id)
        ]
        rows.sort(key=lambda item: str(item.get("observed_at") or ""), reverse=True)
        return rows


class PostgresIndexNowRepository(MemoryIndexNowRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.ta_indexnow_submissions')")
                    row = cur.fetchone() or {}
                conn.commit()
                return bool(row.get("to_regclass"))
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def add_submission(self, **fields: Any) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ta_indexnow_submissions (
                            user_id, host, action_type, urls, engine, endpoint, http_status,
                            accepted, response_body, key_check, submitted_at
                        ) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s::jsonb, NOW())
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields["host"],
                            fields["action_type"],
                            _json(fields.get("urls")),
                            fields.get("engine"),
                            fields.get("endpoint"),
                            fields.get("http_status"),
                            bool(fields.get("accepted")),
                            fields.get("response_body"),
                            _json(fields.get("key_check")),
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

    async def list_submissions(self, user_id: str | None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM ta_indexnow_submissions WHERE user_id = %s ORDER BY submitted_at DESC",
                        (user_id,),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def add_observation(self, **fields: Any) -> dict[str, Any]:
        def _insert() -> dict[str, Any]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ta_indexnow_observations (
                            user_id, submission_id, url, indexing_status, source, note, observed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, NOW())
                        RETURNING *
                        """,
                        (
                            fields.get("user_id"),
                            fields.get("submission_id"),
                            fields["url"],
                            fields.get("indexing_status") or "pending",
                            fields.get("source") or "manual_check",
                            fields.get("note"),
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

    async def list_observations(self, user_id: str | None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM ta_indexnow_observations WHERE user_id = %s ORDER BY observed_at DESC",
                        (user_id,),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)


_repo: MemoryIndexNowRepository | PostgresIndexNowRepository | None = None


def get_indexnow_repository() -> MemoryIndexNowRepository | PostgresIndexNowRepository:
    global _repo
    if _repo is None:
        _repo = MemoryIndexNowRepository() if memory_store_enabled() else PostgresIndexNowRepository()
    return _repo


def reset_indexnow_repository() -> None:
    global _repo, _memory_submissions, _memory_observations
    _memory_submissions = []
    _memory_observations = []
    _repo = None
