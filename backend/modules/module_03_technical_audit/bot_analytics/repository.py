"""Persistence for bot request rows."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from shared.crawler.store import memory_store_enabled
from shared.database.connection import connect_sync

_memory_requests: list[dict[str, Any]] = []
_memory_ranges: list[dict[str, Any]] = []


class Module03Error(RuntimeError):
    """Raised when Module 03 technical audit work fails."""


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

    return json.dumps(value if value is not None else {})


class MemoryBotRepository:
    async def tables_ready(self) -> bool:
        return True

    async def add_requests(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        stored = []
        for fields in rows:
            record = {"id": _id(), "created_at": _now(), **fields}
            _memory_requests.append(record)
            stored.append(deepcopy(record))
        return stored

    async def list_requests(self, user_id: str | None) -> list[dict[str, Any]]:
        rows = [
            deepcopy(item)
            for item in _memory_requests
            if user_id is None or str(item.get("user_id")) == str(user_id)
        ]
        rows.sort(key=lambda item: str(item.get("requested_at") or ""))
        return rows

    async def clear(self, user_id: str | None = None) -> None:
        global _memory_requests
        if user_id is None:
            _memory_requests = []
        else:
            _memory_requests = [item for item in _memory_requests if str(item.get("user_id")) != str(user_id)]

    async def list_ip_ranges(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in _memory_ranges]

    async def replace_ip_ranges(self, source_url: str, rows: list[dict[str, Any]]) -> None:
        global _memory_ranges
        _memory_ranges = [item for item in _memory_ranges if str(item.get("source_url")) != source_url]
        for fields in rows:
            _memory_ranges.append({"id": _id(), **fields})


class PostgresBotRepository(MemoryBotRepository):
    async def tables_ready(self) -> bool:
        def _check() -> bool:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.ta_bot_requests') AS requests")
                    row = cur.fetchone() or {}
                    cur.execute(
                        """
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'ta_bot_requests'
                          AND column_name = 'ip_range_status'
                        """
                    )
                    column = cur.fetchone()
                conn.commit()
                return bool(row.get("requests")) and bool(column)
            finally:
                conn.close()

        return await asyncio.to_thread(_check)

    async def add_requests(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []

        def _insert() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.executemany(
                        """
                        INSERT INTO ta_bot_requests (
                            user_id, ip, user_agent, claimed_bot, verified_bot, verification_status,
                            verification_reason, ptr_hostname, url, method, status_code, requested_at, source,
                            provider, verification_method, dns_status, ip_range_status, matched_cidr,
                            ip_range_source, ip_range_refreshed_at
                        ) VALUES (%(user_id)s, %(ip)s, %(user_agent)s, %(claimed_bot)s, %(verified_bot)s,
                                  %(verification_status)s, %(verification_reason)s, %(ptr_hostname)s,
                                  %(url)s, %(method)s, %(status_code)s,
                                  COALESCE(%(requested_at)s::timestamptz, NOW()), %(source)s,
                                  %(provider)s, %(verification_method)s, %(dns_status)s, %(ip_range_status)s,
                                  %(matched_cidr)s, %(ip_range_source)s, %(ip_range_refreshed_at)s)
                        """,
                        rows,
                    )
                conn.commit()
                return [_serialize(row) for row in rows]
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        return await asyncio.to_thread(_insert)

    async def list_requests(self, user_id: str | None) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM ta_bot_requests WHERE user_id = %s ORDER BY requested_at",
                        (user_id,),
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def list_ip_ranges(self) -> list[dict[str, Any]]:
        def _load() -> list[dict[str, Any]]:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.ta_bot_ip_ranges') AS ranges")
                    exists = cur.fetchone() or {}
                    if not exists.get("ranges"):
                        conn.commit()
                        return []
                    cur.execute(
                        """
                        SELECT provider, crawler_name, cidr, source_url, refreshed_at
                        FROM ta_bot_ip_ranges
                        ORDER BY crawler_name, cidr
                        """
                    )
                    rows = cur.fetchall()
                conn.commit()
                return [_serialize(row) for row in rows]
            finally:
                conn.close()

        return await asyncio.to_thread(_load)

    async def replace_ip_ranges(self, source_url: str, rows: list[dict[str, Any]]) -> None:
        def _replace() -> None:
            conn = connect_sync()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT to_regclass('public.ta_bot_ip_ranges') AS ranges")
                    exists = cur.fetchone() or {}
                    if not exists.get("ranges"):
                        conn.commit()
                        return
                    cur.execute("DELETE FROM ta_bot_ip_ranges WHERE source_url = %s", (source_url,))
                    if rows:
                        cur.executemany(
                            """
                            INSERT INTO ta_bot_ip_ranges (
                                provider, crawler_name, cidr, source_url, refreshed_at
                            ) VALUES (%(provider)s, %(crawler_name)s, %(cidr)s, %(source_url)s, %(refreshed_at)s)
                            """,
                            rows,
                        )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        await asyncio.to_thread(_replace)


_repo: MemoryBotRepository | PostgresBotRepository | None = None


def get_bot_repository() -> MemoryBotRepository | PostgresBotRepository:
    global _repo
    if _repo is None:
        _repo = MemoryBotRepository() if memory_store_enabled() else PostgresBotRepository()
    return _repo


def reset_bot_repository() -> None:
    global _repo, _memory_requests, _memory_ranges
    _memory_requests = []
    _memory_ranges = []
    _repo = None
