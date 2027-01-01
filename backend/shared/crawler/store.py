"""Persistence for shared crawl data and project audit crawls.

Production uses PostgreSQL through psycopg 3. In-memory storage is available
only when USE_MEMORY_STORE is explicitly enabled for development or tests.
"""
from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import uuid4

from config import settings
from shared.crawler.models import utcnow
from shared.crawler.statuses import DISCOVERY_STATUSES


def _id() -> str:
    return str(uuid4())


def _now() -> datetime:
    return utcnow()


def memory_store_enabled() -> bool:
    import os

    return settings.USE_MEMORY_STORE or os.getenv("USE_MEMORY_STORE", "").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def merge_url_record(existing: dict[str, Any] | None, normalized_url: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Apply a partial URL update without clobbering crawled metadata."""
    record = dict(existing or {})
    record.setdefault("id", _id())
    record.setdefault("normalized_url", normalized_url)
    record.setdefault("first_seen_at", _now())
    record.setdefault("inlink_count", 0)
    record.setdefault("error_count", 0)
    record.setdefault("is_seed", False)
    record.setdefault("crawl_status", "discovered")
    record.setdefault("depth", 0)
    for key, value in fields.items():
        if value is None:
            continue
        if key == "crawl_status" and existing:
            current = existing.get("crawl_status")
            if value in {"discovered", "queued"} and current not in DISCOVERY_STATUSES:
                continue
        if key == "is_seed":
            record["is_seed"] = bool(record.get("is_seed")) or bool(value)
            continue
        if key == "depth" and existing and existing.get("depth") is not None:
            record["depth"] = min(int(existing.get("depth") or value), int(value))
            continue
        record[key] = value
    record["normalized_url"] = normalized_url
    record["updated_at"] = _now()
    return record


class StoreInitError(RuntimeError):
    """Raised when the production crawl store cannot be initialized."""



class CrawlStore(Protocol):
    async def get_user(self, user_id: str) -> dict[str, Any] | None: ...
    async def upsert_user(self, user: dict[str, Any]) -> dict[str, Any]: ...
    async def get_project(self, project_id: str) -> dict[str, Any] | None: ...
    async def upsert_project(self, project: dict[str, Any]) -> dict[str, Any]: ...
    async def upsert_domain(self, hostname: str, **fields: Any) -> dict[str, Any]: ...
    async def get_domain(self, hostname: str) -> dict[str, Any] | None: ...
    async def list_domains(self) -> list[dict[str, Any]]: ...
    async def upsert_website(self, origin: str, **fields: Any) -> dict[str, Any]: ...
    async def upsert_url(self, normalized_url: str, **fields: Any) -> dict[str, Any]: ...
    async def get_url(self, normalized_url: str) -> dict[str, Any] | None: ...
    async def list_urls(self) -> list[dict[str, Any]]: ...
    async def upsert_page(self, url_id: str, **fields: Any) -> dict[str, Any]: ...
    async def get_page_by_url(self, normalized_url: str) -> dict[str, Any] | None: ...
    async def list_pages(self) -> list[dict[str, Any]]: ...
    async def upsert_link(self, source_url: str, target_url: str, **fields: Any) -> dict[str, Any]: ...
    async def list_links(self) -> list[dict[str, Any]]: ...
    async def add_snapshot(self, **fields: Any) -> dict[str, Any]: ...
    async def latest_snapshot(self, url_id: str) -> dict[str, Any] | None: ...
    async def add_history(self, **fields: Any) -> dict[str, Any]: ...
    async def list_history(self, limit: int = 100) -> list[dict[str, Any]]: ...
    async def enqueue(self, **fields: Any) -> dict[str, Any] | None: ...
    async def list_queue(self, queue_name: str, status: str | None = None) -> list[dict[str, Any]]: ...
    async def update_queue_item(self, item_id: str, **fields: Any) -> None: ...
    async def get_robots_cache(self, origin: str, user_agent: str) -> dict[str, Any] | None: ...
    async def set_robots_cache(self, origin: str, user_agent: str, **fields: Any) -> None: ...
    async def create_project_crawl(self, **fields: Any) -> dict[str, Any]: ...
    async def get_project_crawl(self, crawl_id: str) -> dict[str, Any] | None: ...
    async def update_project_crawl(self, crawl_id: str, **fields: Any) -> dict[str, Any] | None: ...
    async def upsert_project_crawl_url(self, crawl_id: str, normalized_url: str, **fields: Any) -> dict[str, Any]: ...
    async def list_project_crawl_urls(self, crawl_id: str) -> list[dict[str, Any]]: ...
    async def add_audit_result(self, **fields: Any) -> dict[str, Any]: ...
    async def list_audit_results(self, crawl_id: str) -> list[dict[str, Any]]: ...
    async def list_project_crawls(self, project_id: str) -> list[dict[str, Any]]: ...
    async def stats(self) -> dict[str, Any]: ...


class MemoryStore:
    """Process-local store used by tests and when PostgreSQL is unavailable."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.users: dict[str, dict[str, Any]] = {}
        self.projects: dict[str, dict[str, Any]] = {}
        self.domains: dict[str, dict[str, Any]] = {}
        self.websites: dict[str, dict[str, Any]] = {}
        self.urls: dict[str, dict[str, Any]] = {}
        self.pages: dict[str, dict[str, Any]] = {}
        self.links: dict[tuple[str, str], dict[str, Any]] = {}
        self.snapshots: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self.queue: dict[str, dict[str, Any]] = {}
        self.robots_cache: dict[tuple[str, str], dict[str, Any]] = {}
        self.project_crawls: dict[str, dict[str, Any]] = {}
        self.project_crawl_urls: dict[tuple[str, str], dict[str, Any]] = {}
        self.audit_results: list[dict[str, Any]] = []

    async def get_user(self, user_id: str) -> dict[str, Any] | None:
        return deepcopy(self.users.get(user_id))

    async def upsert_user(self, user: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            user_id = str(user.get("id") or _id())
            record = {**self.users.get(user_id, {}), **user, "id": user_id}
            record.setdefault("created_at", _now())
            self.users[user_id] = record
            return deepcopy(record)

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        return deepcopy(self.projects.get(project_id))

    async def upsert_project(self, project: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            project_id = str(project.get("id") or _id())
            record = {**self.projects.get(project_id, {}), **project, "id": project_id}
            record.setdefault("created_at", _now())
            self.projects[project_id] = record
            return deepcopy(record)

    async def upsert_domain(self, hostname: str, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            existing = self.domains.get(hostname)
            record = existing or {
                "id": _id(),
                "hostname": hostname,
                "discovered_at": _now(),
                "url_count": 0,
            }
            record.update(fields)
            record["hostname"] = hostname
            record["updated_at"] = _now()
            self.domains[hostname] = record
            return deepcopy(record)

    async def get_domain(self, hostname: str) -> dict[str, Any] | None:
        return deepcopy(self.domains.get(hostname))

    async def list_domains(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.domains.values()]

    async def upsert_website(self, origin: str, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            existing = self.websites.get(origin)
            record = existing or {"id": _id(), "origin": origin, "created_at": _now()}
            record.update(fields)
            record["origin"] = origin
            record["updated_at"] = _now()
            self.websites[origin] = record
            return deepcopy(record)

    async def upsert_url(self, normalized_url: str, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            existing = self.urls.get(normalized_url)
            record = merge_url_record(existing, normalized_url, fields)
            self.urls[normalized_url] = record
            return deepcopy(record)

    async def get_url(self, normalized_url: str) -> dict[str, Any] | None:
        return deepcopy(self.urls.get(normalized_url))

    async def list_urls(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.urls.values()]

    async def upsert_page(self, url_id: str, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            existing = self.pages.get(url_id)
            record = existing or {"id": _id(), "url_id": url_id, "created_at": _now()}
            record.update(fields)
            record["url_id"] = url_id
            record["updated_at"] = _now()
            self.pages[url_id] = record
            return deepcopy(record)

    async def get_page_by_url(self, normalized_url: str) -> dict[str, Any] | None:
        url = self.urls.get(normalized_url)
        if not url:
            return None
        page = self.pages.get(url["id"])
        if not page:
            return None
        merged = deepcopy(page)
        merged["normalized_url"] = normalized_url
        merged["url"] = deepcopy(url)
        return merged

    async def list_pages(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.pages.values()]

    async def upsert_link(self, source_url: str, target_url: str, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            key = (source_url, target_url)
            existing = self.links.get(key)
            is_new = existing is None
            record = existing or {
                "id": _id(),
                "source_url": source_url,
                "target_url": target_url,
                "first_seen_at": _now(),
            }
            record.update(fields)
            record["last_seen_at"] = _now()
            self.links[key] = record
            if is_new:
                target = self.urls.get(target_url)
                if target:
                    target["inlink_count"] = int(target.get("inlink_count") or 0) + 1
            return deepcopy(record)

    async def upsert_links_bulk(self, rows: list[dict[str, Any]]) -> int:
        stored = 0
        for row in rows:
            source = str(row.get("source_url") or "")
            target = str(row.get("target_url") or "")
            if not source or not target:
                continue
            await self.upsert_link(source, target, **{key: value for key, value in row.items() if key not in {"source_url", "target_url"}})
            stored += 1
        return stored

    async def list_links(self) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.links.values()]

    async def list_links_for_host(self, host: str) -> list[dict[str, Any]]:
        needle = (host or "").lower().removeprefix("www.")
        rows = []
        for item in self.links.values():
            source = str(item.get("source_url") or "").lower()
            target = str(item.get("target_url") or "").lower()
            if needle and (needle in source or needle in target):
                rows.append(deepcopy(item))
        return rows

    async def list_urls_for_host(self, host: str) -> list[dict[str, Any]]:
        needle = (host or "").lower().removeprefix("www.")
        return [
            deepcopy(item)
            for item in self.urls.values()
            if needle and needle in str(item.get("hostname") or item.get("normalized_url") or "").lower()
        ]

    async def list_pages_meta_for_host(self, host: str) -> list[dict[str, Any]]:
        urls = {str(row.get("id")): row for row in await self.list_urls_for_host(host)}
        rows = []
        for page in self.pages.values():
            url_row = urls.get(str(page.get("url_id") or ""))
            if not url_row:
                continue
            rows.append(
                {
                    "url_id": page.get("url_id"),
                    "http_status": page.get("http_status"),
                    "title": page.get("title"),
                    "final_url": page.get("final_url"),
                    "canonical_url": page.get("canonical_url"),
                }
            )
        return rows

    async def add_snapshot(self, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            record = {"id": _id(), "captured_at": _now(), **fields}
            self.snapshots.append(record)
            return deepcopy(record)

    async def latest_snapshot(self, url_id: str) -> dict[str, Any] | None:
        matches = [item for item in self.snapshots if item.get("url_id") == url_id]
        if not matches:
            return None
        return deepcopy(matches[-1])

    async def add_history(self, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            record = {"id": _id(), "crawled_at": _now(), **fields}
            self.history.append(record)
            return deepcopy(record)

    async def list_history(self, limit: int = 100) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.history[-limit:]]

    async def enqueue(self, **fields: Any) -> dict[str, Any] | None:
        async with self._lock:
            recrawl = bool(fields.pop("recrawl", False))
            queue_name = fields["queue_name"]
            normalized_url = fields["normalized_url"]
            crawl_id = fields.get("project_crawl_id")
            for item in self.queue.values():
                if (
                    item["queue_name"] == queue_name
                    and item["normalized_url"] == normalized_url
                    and item.get("project_crawl_id") == crawl_id
                ):
                    if fields.get("priority", 0) > item.get("priority", 0):
                        item["priority"] = fields["priority"]
                    if item.get("status") in {"pending", "in_progress", "retrying"}:
                        return deepcopy(item)
                    if recrawl and item.get("status") in {"done", "failed", "skipped"}:
                        item["status"] = "pending"
                        item["retry_count"] = 0
                        item["depth"] = fields.get("depth", item.get("depth", 0))
                        item["updated_at"] = _now()
                    return deepcopy(item)
            record = {
                "id": _id(),
                "status": "pending",
                "retry_count": 0,
                "created_at": _now(),
                **fields,
            }
            self.queue[record["id"]] = record
            return deepcopy(record)

    async def list_queue(self, queue_name: str, status: str | None = None) -> list[dict[str, Any]]:
        items = [item for item in self.queue.values() if item["queue_name"] == queue_name]
        if status:
            items = [item for item in items if item.get("status") == status]
        items.sort(key=lambda item: (-float(item.get("priority") or 0), item.get("created_at") or _now()))
        return [deepcopy(item) for item in items]

    async def update_queue_item(self, item_id: str, **fields: Any) -> None:
        async with self._lock:
            if item_id in self.queue:
                self.queue[item_id].update(fields)
                self.queue[item_id]["updated_at"] = _now()

    async def get_robots_cache(self, origin: str, user_agent: str) -> dict[str, Any] | None:
        return deepcopy(self.robots_cache.get((origin, user_agent)))

    async def set_robots_cache(self, origin: str, user_agent: str, **fields: Any) -> None:
        async with self._lock:
            self.robots_cache[(origin, user_agent)] = {
                "origin": origin,
                "user_agent": user_agent,
                "fetched_at": _now(),
                **fields,
            }

    async def create_project_crawl(self, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            record = {
                "id": _id(),
                "status": "queued",
                "created_at": _now(),
                "urls_crawled": 0,
                "urls_discovered": 0,
                **fields,
            }
            self.project_crawls[record["id"]] = record
            return deepcopy(record)

    async def get_project_crawl(self, crawl_id: str) -> dict[str, Any] | None:
        return deepcopy(self.project_crawls.get(crawl_id))

    async def update_project_crawl(self, crawl_id: str, **fields: Any) -> dict[str, Any] | None:
        async with self._lock:
            record = self.project_crawls.get(crawl_id)
            if not record:
                return None
            record.update(fields)
            record["updated_at"] = _now()
            return deepcopy(record)

    async def upsert_project_crawl_url(
        self, crawl_id: str, normalized_url: str, **fields: Any
    ) -> dict[str, Any]:
        async with self._lock:
            key = (crawl_id, normalized_url)
            record = self.project_crawl_urls.get(key) or {
                "id": _id(),
                "project_crawl_id": crawl_id,
                "normalized_url": normalized_url,
                "created_at": _now(),
            }
            record.update(fields)
            self.project_crawl_urls[key] = record
            return deepcopy(record)

    async def list_project_crawl_urls(self, crawl_id: str) -> list[dict[str, Any]]:
        return [
            deepcopy(item)
            for item in self.project_crawl_urls.values()
            if item["project_crawl_id"] == crawl_id
        ]

    async def add_audit_result(self, **fields: Any) -> dict[str, Any]:
        async with self._lock:
            record = {"id": _id(), "created_at": _now(), **fields}
            self.audit_results.append(record)
            return deepcopy(record)

    async def list_audit_results(self, crawl_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.audit_results if item.get("project_crawl_id") == crawl_id]

    async def list_project_crawls(self, project_id: str) -> list[dict[str, Any]]:
        rows = [item for item in self.project_crawls.values() if str(item.get("project_id")) == str(project_id)]
        rows.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return [deepcopy(item) for item in rows]

    async def stats(self) -> dict[str, Any]:
        return {
            "domains": len(self.domains),
            "websites": len(self.websites),
            "urls": len(self.urls),
            "pages": len(self.pages),
            "links": len(self.links),
            "queue": len(self.queue),
            "history": len(self.history),
            "snapshots": len(self.snapshots),
        }


class PostgresStore:
    """psycopg 3 store for the crawler schema. Does not apply migrations."""

    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(self.database_url, row_factory=dict_row, connect_timeout=15)

    def _fetchone_sync(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
            conn.commit()
            return dict(row) if row else None

    def _fetchall_sync(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
            conn.commit()
            return [dict(row) for row in rows]

    def _execute_sync(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
            conn.commit()

    async def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        return await asyncio.to_thread(self._fetchone_sync, sql, params)

    async def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._fetchall_sync, sql, params)

    async def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        await asyncio.to_thread(self._execute_sync, sql, params)

    async def tables_ready(self) -> bool:
        row = await self._fetchone(
            """
            SELECT COUNT(*) AS count
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'urls'
            """
        )
        return bool(row and int(row["count"]) > 0)

    async def get_user(self, user_id: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM users WHERE id = %s", (user_id,))

    async def upsert_user(self, user: dict[str, Any]) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO users (id, email)
            VALUES (%s, %s)
            ON CONFLICT (id) DO UPDATE SET email = EXCLUDED.email
            RETURNING *
            """,
            (user.get("id") or _id(), user.get("email") or f"{user.get('id')}@example.local"),
        )
        return row or user

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM projects WHERE id = %s", (project_id,))

    async def upsert_project(self, project: dict[str, Any]) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO projects (id, owner_id, name, root_url)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE
            SET name = EXCLUDED.name, root_url = EXCLUDED.root_url, owner_id = EXCLUDED.owner_id
            RETURNING *
            """,
            (
                project.get("id") or _id(),
                project["owner_id"],
                project.get("name") or "Project",
                project.get("root_url"),
            ),
        )
        return row or project

    async def upsert_domain(self, hostname: str, **fields: Any) -> dict[str, Any]:
        url_count = fields.get("url_count")
        row = await self._fetchone(
            """
            INSERT INTO domains (hostname, last_crawled_at, url_count, discovered_from)
            VALUES (%s, %s, COALESCE(%s, 0), %s)
            ON CONFLICT (hostname) DO UPDATE
            SET last_crawled_at = COALESCE(EXCLUDED.last_crawled_at, domains.last_crawled_at),
                url_count = COALESCE(%s, domains.url_count),
                discovered_from = COALESCE(EXCLUDED.discovered_from, domains.discovered_from),
                updated_at = NOW()
            RETURNING *
            """,
            (
                hostname,
                fields.get("last_crawled_at"),
                url_count,
                fields.get("discovered_from"),
                url_count,
            ),
        )
        return row or {"hostname": hostname, **fields}

    async def get_domain(self, hostname: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM domains WHERE hostname = %s", (hostname,))

    async def list_domains(self) -> list[dict[str, Any]]:
        return await self._fetchall("SELECT * FROM domains ORDER BY hostname")

    async def upsert_website(self, origin: str, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO websites (origin, hostname)
            VALUES (%s, %s)
            ON CONFLICT (origin) DO UPDATE SET updated_at = NOW()
            RETURNING *
            """,
            (origin, fields.get("hostname")),
        )
        return row or {"origin": origin, **fields}

    async def upsert_url(self, normalized_url: str, **fields: Any) -> dict[str, Any]:
        existing = await self.get_url(normalized_url)
        merged = merge_url_record(existing, normalized_url, fields)
        row = await self._fetchone(
            """
            INSERT INTO urls (
                id, normalized_url, hostname, scheme, source_crawler, crawl_status, depth,
                inlink_count, error_count, is_seed, last_http_status, last_crawled_at, next_crawl_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (normalized_url) DO UPDATE SET
                hostname = COALESCE(EXCLUDED.hostname, urls.hostname),
                scheme = COALESCE(EXCLUDED.scheme, urls.scheme),
                source_crawler = COALESCE(EXCLUDED.source_crawler, urls.source_crawler),
                crawl_status = CASE
                    WHEN EXCLUDED.crawl_status IN ('discovered', 'queued')
                         AND urls.crawl_status NOT IN ('discovered', 'queued')
                    THEN urls.crawl_status
                    ELSE COALESCE(EXCLUDED.crawl_status, urls.crawl_status)
                END,
                depth = LEAST(urls.depth, EXCLUDED.depth),
                inlink_count = COALESCE(EXCLUDED.inlink_count, urls.inlink_count),
                error_count = COALESCE(EXCLUDED.error_count, urls.error_count),
                is_seed = urls.is_seed OR EXCLUDED.is_seed,
                last_http_status = COALESCE(EXCLUDED.last_http_status, urls.last_http_status),
                last_crawled_at = COALESCE(EXCLUDED.last_crawled_at, urls.last_crawled_at),
                next_crawl_at = COALESCE(EXCLUDED.next_crawl_at, urls.next_crawl_at),
                updated_at = NOW()
            RETURNING *
            """,
            (
                merged.get("id") or _id(),
                normalized_url,
                merged.get("hostname") if "hostname" in fields or not existing else existing.get("hostname"),
                merged.get("scheme") if "scheme" in fields or not existing else existing.get("scheme"),
                merged.get("source_crawler"),
                merged.get("crawl_status") or "discovered",
                int(merged.get("depth") or 0),
                int(merged.get("inlink_count") or 0),
                int(merged.get("error_count") or 0),
                bool(merged.get("is_seed")),
                merged.get("last_http_status"),
                merged.get("last_crawled_at"),
                merged.get("next_crawl_at"),
            ),
        )
        return row or merged

    async def get_url(self, normalized_url: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM urls WHERE normalized_url = %s", (normalized_url,))

    async def list_urls(self) -> list[dict[str, Any]]:
        return await self._fetchall("SELECT * FROM urls")

    async def upsert_page(self, url_id: str, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO pages (
                url_id, http_status, final_url, canonical_url, title, meta_description,
                content_hash, headings, images, html, redirect_chain, robots_meta,
                last_crawled_at, last_successful_crawl_at, source_crawler, freshness_seconds
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s::jsonb, %s, %s, %s, %s, %s)
            ON CONFLICT (url_id) DO UPDATE SET
                http_status = EXCLUDED.http_status,
                final_url = EXCLUDED.final_url,
                canonical_url = EXCLUDED.canonical_url,
                title = EXCLUDED.title,
                meta_description = EXCLUDED.meta_description,
                content_hash = EXCLUDED.content_hash,
                headings = EXCLUDED.headings,
                images = EXCLUDED.images,
                html = EXCLUDED.html,
                redirect_chain = EXCLUDED.redirect_chain,
                robots_meta = EXCLUDED.robots_meta,
                last_crawled_at = EXCLUDED.last_crawled_at,
                last_successful_crawl_at = COALESCE(EXCLUDED.last_successful_crawl_at, pages.last_successful_crawl_at),
                source_crawler = EXCLUDED.source_crawler,
                freshness_seconds = EXCLUDED.freshness_seconds,
                updated_at = NOW()
            RETURNING *
            """,
            (
                url_id,
                fields.get("http_status"),
                fields.get("final_url"),
                fields.get("canonical_url"),
                fields.get("title"),
                fields.get("meta_description"),
                fields.get("content_hash"),
                json.dumps(fields.get("headings") or {}),
                json.dumps(fields.get("images") or []),
                fields.get("html"),
                json.dumps(fields.get("redirect_chain") or []),
                fields.get("robots_meta"),
                fields.get("last_crawled_at"),
                fields.get("last_successful_crawl_at"),
                fields.get("source_crawler"),
                fields.get("freshness_seconds"),
            ),
        )
        return row or {"url_id": url_id, **fields}

    async def get_page_by_url(self, normalized_url: str) -> dict[str, Any] | None:
        return await self._fetchone(
            """
            SELECT pages.*, urls.normalized_url
            FROM pages
            JOIN urls ON urls.id = pages.url_id
            WHERE urls.normalized_url = %s
            """,
            (normalized_url,),
        )

    async def list_pages(self) -> list[dict[str, Any]]:
        return await self._fetchall("SELECT * FROM pages")

    async def upsert_link(self, source_url: str, target_url: str, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO links (source_url, target_url, anchor_text, rel, nofollow, is_internal)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_url, target_url) DO UPDATE SET
                anchor_text = EXCLUDED.anchor_text,
                rel = EXCLUDED.rel,
                nofollow = EXCLUDED.nofollow,
                last_seen_at = NOW()
            RETURNING *, (xmax = 0) AS inserted
            """,
            (
                source_url,
                target_url,
                fields.get("anchor_text"),
                fields.get("rel"),
                fields.get("nofollow", False),
                fields.get("is_internal", False),
            ),
        )
        if row and row.get("inserted"):
            await self._execute(
                "UPDATE urls SET inlink_count = inlink_count + 1, updated_at = NOW() WHERE normalized_url = %s",
                (target_url,),
            )
        if row:
            row.pop("inserted", None)
        return row or {"source_url": source_url, "target_url": target_url, **fields}

    async def upsert_links_bulk(self, rows: list[dict[str, Any]]) -> int:
        payload = [
            row
            for row in rows
            if row.get("source_url") and row.get("target_url")
        ]
        if not payload:
            return 0

        def _run() -> int:
            stored = 0
            with self._connect() as conn:
                with conn.cursor() as cur:
                    for row in payload:
                        cur.execute(
                            """
                            INSERT INTO links (source_url, target_url, anchor_text, rel, nofollow, is_internal)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (source_url, target_url) DO UPDATE SET
                                anchor_text = EXCLUDED.anchor_text,
                                rel = EXCLUDED.rel,
                                nofollow = EXCLUDED.nofollow,
                                last_seen_at = NOW()
                            RETURNING (xmax = 0) AS inserted, target_url
                            """,
                            (
                                row["source_url"],
                                row["target_url"],
                                row.get("anchor_text"),
                                row.get("rel"),
                                bool(row.get("nofollow")),
                                bool(row.get("is_internal")),
                            ),
                        )
                        result = cur.fetchone() or {}
                        if result.get("inserted"):
                            cur.execute(
                                "UPDATE urls SET inlink_count = inlink_count + 1, updated_at = NOW() WHERE normalized_url = %s",
                                (row["target_url"],),
                            )
                        stored += 1
                conn.commit()
            return stored

        return await asyncio.to_thread(_run)

    async def list_links(self) -> list[dict[str, Any]]:
        return await self._fetchall("SELECT * FROM links")

    async def list_links_for_host(self, host: str) -> list[dict[str, Any]]:
        needle = f"%{(host or '').lower().removeprefix('www.')}%"
        return await self._fetchall(
            """
            SELECT * FROM links
            WHERE source_url ILIKE %s OR target_url ILIKE %s
            LIMIT 5000
            """,
            (needle, needle),
        )

    async def list_urls_for_host(self, host: str) -> list[dict[str, Any]]:
        apex = (host or "").lower().removeprefix("www.")
        return await self._fetchall(
            """
            SELECT * FROM urls
            WHERE hostname = %s OR hostname LIKE %s
            LIMIT 500
            """,
            (apex, f"%.{apex}"),
        )

    async def list_pages_meta_for_host(self, host: str) -> list[dict[str, Any]]:
        apex = (host or "").lower().removeprefix("www.")
        return await self._fetchall(
            """
            SELECT pages.url_id, pages.http_status, pages.title, pages.final_url, pages.canonical_url
            FROM pages
            JOIN urls ON urls.id = pages.url_id
            WHERE urls.hostname = %s OR urls.hostname LIKE %s
            LIMIT 500
            """,
            (apex, f"%.{apex}"),
        )

    async def add_snapshot(self, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO page_snapshots (url_id, content_hash, http_status, title, source_crawler)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields.get("url_id"),
                fields.get("content_hash"),
                fields.get("http_status"),
                fields.get("title"),
                fields.get("source_crawler"),
            ),
        )
        return row or fields

    async def latest_snapshot(self, url_id: str) -> dict[str, Any] | None:
        return await self._fetchone(
            """
            SELECT * FROM page_snapshots
            WHERE url_id = %s
            ORDER BY captured_at DESC
            LIMIT 1
            """,
            (url_id,),
        )

    async def add_history(self, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO crawl_history (
                url_id, normalized_url, source_crawler, http_status, crawl_status,
                content_hash, error, reused
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields.get("url_id"),
                fields.get("normalized_url"),
                fields.get("source_crawler"),
                fields.get("http_status"),
                fields.get("crawl_status"),
                fields.get("content_hash"),
                fields.get("error"),
                fields.get("reused", False),
            ),
        )
        return row or fields

    async def list_history(self, limit: int = 100) -> list[dict[str, Any]]:
        return await self._fetchall(
            "SELECT * FROM crawl_history ORDER BY crawled_at DESC LIMIT %s",
            (limit,),
        )

    async def enqueue(self, **fields: Any) -> dict[str, Any] | None:
        recrawl = bool(fields.get("recrawl", False))
        row = await self._fetchone(
            """
            INSERT INTO crawl_queue (
                queue_name, normalized_url, priority, depth, status, project_crawl_id, source_crawler, is_seed
            ) VALUES (%s, %s, %s, %s, 'pending', %s, %s, %s)
            ON CONFLICT (queue_name, normalized_url, queue_scope)
            DO UPDATE SET
                priority = GREATEST(crawl_queue.priority, EXCLUDED.priority),
                depth = LEAST(crawl_queue.depth, EXCLUDED.depth),
                is_seed = crawl_queue.is_seed OR EXCLUDED.is_seed,
                status = CASE
                    WHEN crawl_queue.status IN ('pending', 'in_progress', 'retrying') THEN crawl_queue.status
                    WHEN %s AND crawl_queue.status IN ('done', 'failed', 'skipped') THEN 'pending'
                    ELSE crawl_queue.status
                END,
                retry_count = CASE
                    WHEN %s AND crawl_queue.status IN ('done', 'failed', 'skipped') THEN 0
                    ELSE crawl_queue.retry_count
                END,
                updated_at = NOW()
            RETURNING *
            """,
            (
                fields["queue_name"],
                fields["normalized_url"],
                fields.get("priority", 0),
                fields.get("depth", 0),
                fields.get("project_crawl_id"),
                fields.get("source_crawler"),
                bool(fields.get("is_seed", False)),
                recrawl,
                recrawl,
            ),
        )
        return row

    async def list_queue(self, queue_name: str, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return await self._fetchall(
                """
                SELECT * FROM crawl_queue
                WHERE queue_name = %s AND status = %s
                ORDER BY priority DESC, created_at ASC
                """,
                (queue_name, status),
            )
        return await self._fetchall(
            """
            SELECT * FROM crawl_queue
            WHERE queue_name = %s
            ORDER BY priority DESC, created_at ASC
            """,
            (queue_name,),
        )

    async def update_queue_item(self, item_id: str, **fields: Any) -> None:
        await self._execute(
            """
            UPDATE crawl_queue
            SET status = COALESCE(%s, status),
                retry_count = COALESCE(%s, retry_count),
                updated_at = NOW()
            WHERE id = %s
            """,
            (fields.get("status"), fields.get("retry_count"), item_id),
        )

    async def get_robots_cache(self, origin: str, user_agent: str) -> dict[str, Any] | None:
        return await self._fetchone(
            "SELECT * FROM robots_cache WHERE origin = %s AND user_agent = %s",
            (origin, user_agent),
        )

    async def set_robots_cache(self, origin: str, user_agent: str, **fields: Any) -> None:
        await self._execute(
            """
            INSERT INTO robots_cache (origin, user_agent, body, policy_json, status_code)
            VALUES (%s, %s, %s, %s::jsonb, %s)
            ON CONFLICT (origin, user_agent) DO UPDATE SET
                body = EXCLUDED.body,
                policy_json = EXCLUDED.policy_json,
                status_code = EXCLUDED.status_code,
                fetched_at = NOW()
            """,
            (
                origin,
                user_agent,
                fields.get("body"),
                json.dumps(fields.get("policy_json") or {}),
                fields.get("status_code"),
            ),
        )

    async def create_project_crawl(self, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO project_crawls (
                project_id, start_url, status, max_urls, max_depth, concurrency,
                urls_per_minute, include_subdomains, render_js
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["project_id"],
                fields["start_url"],
                fields.get("status", "queued"),
                fields.get("max_urls"),
                fields.get("max_depth"),
                fields.get("concurrency"),
                fields.get("urls_per_minute"),
                fields.get("include_subdomains", False),
                fields.get("render_js", False),
            ),
        )
        return row or fields

    async def get_project_crawl(self, crawl_id: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM project_crawls WHERE id = %s", (crawl_id,))

    async def update_project_crawl(self, crawl_id: str, **fields: Any) -> dict[str, Any] | None:
        current = await self.get_project_crawl(crawl_id)
        if not current:
            return None
        row = await self._fetchone(
            """
            UPDATE project_crawls SET
                status = COALESCE(%s, status),
                urls_crawled = COALESCE(%s, urls_crawled),
                urls_discovered = COALESCE(%s, urls_discovered),
                error = COALESCE(%s, error),
                started_at = COALESCE(%s, started_at),
                finished_at = COALESCE(%s, finished_at),
                updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (
                fields.get("status"),
                fields.get("urls_crawled"),
                fields.get("urls_discovered"),
                fields.get("error"),
                fields.get("started_at"),
                fields.get("finished_at"),
                crawl_id,
            ),
        )
        return row

    async def upsert_project_crawl_url(
        self, crawl_id: str, normalized_url: str, **fields: Any
    ) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO project_crawl_urls (
                project_crawl_id, normalized_url, http_status, crawl_status, reused
            ) VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (project_crawl_id, normalized_url) DO UPDATE SET
                http_status = EXCLUDED.http_status,
                crawl_status = EXCLUDED.crawl_status,
                reused = EXCLUDED.reused
            RETURNING *
            """,
            (
                crawl_id,
                normalized_url,
                fields.get("http_status"),
                fields.get("crawl_status"),
                fields.get("reused", False),
            ),
        )
        return row or {"project_crawl_id": crawl_id, "normalized_url": normalized_url, **fields}

    async def list_project_crawl_urls(self, crawl_id: str) -> list[dict[str, Any]]:
        return await self._fetchall(
            "SELECT * FROM project_crawl_urls WHERE project_crawl_id = %s",
            (crawl_id,),
        )

    async def add_audit_result(self, **fields: Any) -> dict[str, Any]:
        row = await self._fetchone(
            """
            INSERT INTO audit_results (
                project_crawl_id, normalized_url, http_status, title, meta_description,
                canonical_url, payload
            ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING *
            """,
            (
                fields.get("project_crawl_id"),
                fields.get("normalized_url"),
                fields.get("http_status"),
                fields.get("title"),
                fields.get("meta_description"),
                fields.get("canonical_url"),
                json.dumps(fields.get("payload") or {}),
            ),
        )
        return row or fields

    async def list_audit_results(self, crawl_id: str) -> list[dict[str, Any]]:
        return await self._fetchall(
            "SELECT * FROM audit_results WHERE project_crawl_id = %s ORDER BY created_at",
            (crawl_id,),
        )

    async def list_project_crawls(self, project_id: str) -> list[dict[str, Any]]:
        return await self._fetchall(
            """
            SELECT * FROM project_crawls
            WHERE project_id = %s
            ORDER BY created_at DESC
            """,
            (project_id,),
        )

    async def stats(self) -> dict[str, Any]:
        row = await self._fetchone(
            """
            SELECT
                (SELECT COUNT(*) FROM domains) AS domains,
                (SELECT COUNT(*) FROM websites) AS websites,
                (SELECT COUNT(*) FROM urls) AS urls,
                (SELECT COUNT(*) FROM pages) AS pages,
                (SELECT COUNT(*) FROM links) AS links,
                (SELECT COUNT(*) FROM crawl_queue) AS queue,
                (SELECT COUNT(*) FROM crawl_history) AS history,
                (SELECT COUNT(*) FROM page_snapshots) AS snapshots
            """
        )
        return row or {}


_store: CrawlStore | None = None


def get_store() -> CrawlStore:
    global _store
    if _store is None:
        if memory_store_enabled():
            _store = MemoryStore()
        else:
            raise StoreInitError(
                "Crawl store is not initialized. Production requires PostgreSQL; "
                "set USE_MEMORY_STORE=true only for explicit development or tests."
            )
    return _store


def set_store(store: CrawlStore) -> None:
    global _store
    _store = store


async def init_store() -> CrawlStore:
    """Initialize PostgreSQL storage, or memory only when explicitly configured."""
    if memory_store_enabled():
        store: CrawlStore = MemoryStore()
        set_store(store)
        return store
    if not settings.DATABASE_URL:
        raise StoreInitError("DATABASE_URL is required unless USE_MEMORY_STORE=true")
    pg_store = PostgresStore(settings.DATABASE_URL)
    try:
        ready = await pg_store.tables_ready()
    except Exception as exc:
        raise StoreInitError(f"PostgreSQL connection failed: {exc}") from exc
    if not ready:
        raise StoreInitError(
            "PostgreSQL is reachable but crawler tables are missing. Apply the crawler SQL migrations."
        )
    set_store(pg_store)
    return pg_store


def reset_store() -> MemoryStore:
    store = MemoryStore()
    set_store(store)
    return store

