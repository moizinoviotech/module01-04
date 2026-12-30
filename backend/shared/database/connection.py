"""PostgreSQL connections using psycopg 3.

Windows default event loops cannot run psycopg in async mode, so this module
uses synchronous connections and lets callers execute them in a worker thread.
"""
from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row

from config import settings


def project_ref_from_settings() -> str | None:
    """Return the configured Supabase project ref without exposing secrets."""
    host = urlparse(settings.SUPABASE_URL or "").hostname or ""
    if host.endswith(".supabase.co"):
        return host.split(".", 1)[0]
    user = urlparse(settings.DATABASE_URL or "").username or ""
    if user.startswith("postgres.") and len(user) > len("postgres."):
        return user.split(".", 1)[1]
    return None


def connect_sync() -> psycopg.Connection[Any]:
    """Open a synchronous PostgreSQL connection."""
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(
        settings.DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=15,
    )


@contextmanager
def connection_sync() -> Iterator[psycopg.Connection[Any]]:
    """Yield a synchronous database connection and close it afterwards."""
    conn = connect_sync()
    try:
        yield conn
    finally:
        conn.close()


def ping_sync() -> dict[str, Any]:
    """Run a simple query and return non-secret connection metadata."""
    with connection_sync() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database() AS database, current_user AS db_user")
            row = cur.fetchone() or {}
            cur.execute("SELECT 1 AS ok")
            cur.fetchone()
        conn.commit()
    return {
        "ok": True,
        "database": row.get("database"),
        "project_ref": project_ref_from_settings(),
    }


async def ping() -> bool:
    """Return True when the configured database accepts a simple query."""
    try:
        result = await asyncio.to_thread(ping_sync)
        return bool(result.get("ok"))
    except Exception:
        return False


async def database_health() -> dict[str, Any]:
    """Return a health payload suitable for the public health endpoint."""
    if settings.USE_MEMORY_STORE:
        return {
            "ok": True,
            "store": "memory",
            "project_ref": project_ref_from_settings(),
            "detail": "In-memory store enabled by explicit configuration",
        }
    try:
        payload = await asyncio.to_thread(ping_sync)
        payload["store"] = "postgres"
        return payload
    except Exception as exc:
        return {
            "ok": False,
            "store": "postgres",
            "project_ref": project_ref_from_settings(),
            "detail": str(exc),
        }
