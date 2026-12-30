"""Pooled PostgreSQL access for Module 01 repositories.

Crawler store connections stay unchanged. Module 01 reuses a small pool so
listing, discovery, and reports do not open a new remote connection per query.
"""
from __future__ import annotations

import atexit
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from queue import Empty, Full, Queue
from typing import Any

import psycopg

from shared.database.connection import connect_sync

_POOL_SIZE = 8
_pool: Queue[psycopg.Connection[Any]] | None = None
_lock = threading.Lock()


def _ensure_pool() -> Queue[psycopg.Connection[Any]]:
    global _pool
    if _pool is None:
        with _lock:
            if _pool is None:
                _pool = Queue(maxsize=_POOL_SIZE)
    return _pool


def _healthy(conn: psycopg.Connection[Any]) -> bool:
    if conn.closed:
        return False
    try:
        return conn.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
    except Exception:
        return False


def acquire_connection() -> psycopg.Connection[Any]:
    """Borrow a live connection from the Module 01 pool."""
    pool = _ensure_pool()
    while True:
        try:
            conn = pool.get_nowait()
        except Empty:
            return connect_sync()
        if _healthy(conn):
            return conn
        try:
            conn.close()
        except Exception:
            pass


def release_connection(conn: psycopg.Connection[Any] | None) -> None:
    """Return a connection to the pool or close it when the pool is full."""
    if conn is None:
        return
    if not _healthy(conn):
        try:
            if not conn.closed:
                conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        return
    try:
        _ensure_pool().put_nowait(conn)
    except Full:
        conn.close()


@contextmanager
def module_connection() -> Iterator[psycopg.Connection[Any]]:
    """Yield a pooled Module 01 connection and commit or roll back afterwards."""
    conn = acquire_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            conn = None  # type: ignore[assignment]
        raise
    finally:
        release_connection(conn)


def close_pool() -> None:
    """Close idle pooled connections so process reload can exit cleanly."""
    pool = _pool
    if pool is None:
        return
    while True:
        try:
            conn = pool.get_nowait()
        except Empty:
            break
        try:
            conn.close()
        except Exception:
            pass


atexit.register(close_pool)
