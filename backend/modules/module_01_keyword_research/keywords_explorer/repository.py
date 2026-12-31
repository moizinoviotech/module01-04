"""Persistence for Module 01 keyword records.

Uses the existing PostgreSQL connection in production and an in-memory store
when USE_MEMORY_STORE is enabled for tests.
"""
from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID, uuid4

from modules.module_01_keyword_research.keywords_explorer.metric_filters import matches_metric_filters
from modules.module_01_keyword_research.shared_services.db import module_connection
from shared.crawler.store import memory_store_enabled


def _id() -> str:
    return str(uuid4())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def serialize_value(value: Any) -> Any:
    """Convert database values into JSON-friendly Python types."""
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: serialize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    return value


def serialize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: serialize_value(value) for key, value in row.items()}


class KeywordRepositoryError(RuntimeError):
    """Raised when Module 01 persistence fails."""


class KeywordRepository(Protocol):
    async def upsert_keyword(self, **fields: Any) -> dict[str, Any]: ...
    async def get_keyword(self, keyword_id: str) -> dict[str, Any] | None: ...
    async def get_keyword_by_normalized(
        self, normalized: str, market: str, language: str
    ) -> dict[str, Any] | None: ...
    async def list_keywords(self, **filters: Any) -> tuple[list[dict[str, Any]], int]: ...
    async def list_all_keywords(self, market: str, language: str) -> list[dict[str, Any]]: ...
    async def delete_keyword(self, keyword_id: str) -> bool: ...
    async def upsert_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]: ...
    async def upsert_volume_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]: ...
    async def upsert_source(self, keyword_id: str, **fields: Any) -> dict[str, Any]: ...
    async def list_sources(self, keyword_id: str) -> list[dict[str, Any]]: ...
    async def upsert_suggestion(self, **fields: Any) -> dict[str, Any]: ...
    async def upsert_intent(self, keyword_id: str, **fields: Any) -> dict[str, Any]: ...
    async def replace_clusters(
        self, market: str, clusters: list[dict[str, Any]], parent_topics: list[dict[str, Any]]
    ) -> list[dict[str, Any]]: ...
    async def list_clusters(self, market: str) -> list[dict[str, Any]]: ...
    async def list_topics(self, market: str) -> list[dict[str, Any]]: ...
    async def add_history(self, action: str, payload: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]: ...
    async def list_history(self, limit: int = 50) -> list[dict[str, Any]]: ...
    async def crawler_ids_exist(self) -> bool: ...


class MemoryKeywordRepository:
    """Process-local Module 01 store used by tests."""

    def __init__(self) -> None:
        self.keywords: dict[str, dict[str, Any]] = {}
        self.metrics: dict[str, dict[str, Any]] = {}
        self.sources: dict[str, list[dict[str, Any]]] = {}
        self.suggestions: list[dict[str, Any]] = []
        self.intents: dict[str, dict[str, Any]] = {}
        self.clusters: dict[str, dict[str, Any]] = {}
        self.assignments: dict[str, dict[str, Any]] = {}
        self.topics: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []

    def _unique_key(self, normalized: str, market: str, language: str) -> tuple[str, str, str]:
        return (normalized, market, language)

    async def upsert_keyword(self, **fields: Any) -> dict[str, Any]:
        normalized = fields["normalized_keyword"]
        market = fields.get("market") or "default"
        language = fields.get("language") or "en"
        existing = await self.get_keyword_by_normalized(normalized, market, language)
        if existing:
            record = self.keywords[existing["id"]]
            record["keyword"] = fields.get("keyword") or record["keyword"]
            record["updated_at"] = _now()
            return deepcopy(record)
        keyword_id = str(fields.get("id") or _id())
        record = {
            "id": keyword_id,
            "keyword": fields.get("keyword") or normalized,
            "normalized_keyword": normalized,
            "market": market,
            "language": language,
            "source": fields.get("source") or "manual",
            "search_volume": None,
            "cpc": None,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self.keywords[keyword_id] = record
        return deepcopy(record)

    async def get_keyword(self, keyword_id: str) -> dict[str, Any] | None:
        record = self.keywords.get(keyword_id)
        return deepcopy(record) if record else None

    async def get_keyword_by_normalized(
        self, normalized: str, market: str, language: str
    ) -> dict[str, Any] | None:
        for record in self.keywords.values():
            if (
                record["normalized_keyword"] == normalized
                and record["market"] == market
                and record["language"] == language
            ):
                return deepcopy(record)
        return None

    async def hydrate_keyword(self, keyword_id: str) -> dict[str, Any] | None:
        record = self.keywords.get(keyword_id)
        if not record:
            return None
        return await self._hydrate(record)

    async def hydrate_keywords(self, keyword_ids: list[str]) -> list[dict[str, Any]]:
        rows = []
        for keyword_id in keyword_ids:
            hydrated = await self.hydrate_keyword(str(keyword_id))
            if hydrated:
                rows.append(hydrated)
        return rows

    async def _hydrate(self, record: dict[str, Any]) -> dict[str, Any]:
        keyword_id = record["id"]
        assignment = self.assignments.get(keyword_id)
        cluster = self.clusters.get(assignment["cluster_id"]) if assignment else None
        topic = self.topics.get(cluster["id"]) if cluster else None
        return {
            **deepcopy(record),
            "metrics": deepcopy(self.metrics.get(keyword_id)),
            "intent": deepcopy(self.intents.get(keyword_id)),
            "sources": deepcopy(self.sources.get(keyword_id, [])),
            "cluster": deepcopy(cluster) if cluster else None,
            "cluster_assignment": deepcopy(assignment) if assignment else None,
            "parent_topic": deepcopy(topic) if topic else None,
        }

    async def list_keywords(self, **filters: Any) -> tuple[list[dict[str, Any]], int]:
        rows = list(self.keywords.values())
        query = (filters.get("q") or "").strip().lower()
        if query:
            rows = [
                row
                for row in rows
                if query in str(row.get("keyword") or "").lower()
                or query in str(row.get("normalized_keyword") or "").lower()
            ]
        if filters.get("market"):
            rows = [row for row in rows if row.get("market") == filters["market"]]
        if filters.get("language"):
            rows = [row for row in rows if row.get("language") == filters["language"]]
        if filters.get("source"):
            rows = [row for row in rows if row.get("source") == filters["source"]]
        hydrated = [await self._hydrate(record) for record in rows]
        if filters.get("intent"):
            hydrated = [
                row
                for row in hydrated
                if (row.get("intent") or {}).get("intent") == filters["intent"]
            ]
        if filters.get("cluster_id"):
            hydrated = [
                row
                for row in hydrated
                if (row.get("cluster") or {}).get("id") == filters["cluster_id"]
            ]
        hydrated = [row for row in hydrated if matches_metric_filters(row, filters)]
        hydrated.sort(key=lambda item: item.get("normalized_keyword") or "")
        total = len(hydrated)
        offset = int(filters.get("offset") or 0)
        limit = int(filters.get("limit") or 50)
        return hydrated[offset : offset + limit], total

    async def list_all_keywords(self, market: str, language: str) -> list[dict[str, Any]]:
        rows, _ = await self.list_keywords(market=market, language=language, limit=10000, offset=0)
        return rows

    async def delete_keyword(self, keyword_id: str) -> bool:
        if keyword_id not in self.keywords:
            return False
        self.keywords.pop(keyword_id, None)
        self.metrics.pop(keyword_id, None)
        self.sources.pop(keyword_id, None)
        self.intents.pop(keyword_id, None)
        assignment = self.assignments.pop(keyword_id, None)
        self.suggestions = [
            item for item in self.suggestions if item.get("suggested_keyword_id") != keyword_id
        ]
        if assignment:
            cluster_id = assignment["cluster_id"]
            remaining = [
                item for item in self.assignments.values() if item.get("cluster_id") == cluster_id
            ]
            if not remaining:
                self.clusters.pop(cluster_id, None)
                self.topics.pop(cluster_id, None)
        return True

    async def upsert_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        existing = self.metrics.get(keyword_id, {})
        record = {
            "id": existing.get("id") or _id(),
            "keyword_id": keyword_id,
            "difficulty": fields.get("difficulty"),
            "difficulty_method": fields.get("difficulty_method"),
            "difficulty_signals": fields.get("difficulty_signals") or {},
            "search_volume": fields["search_volume"] if "search_volume" in fields else existing.get("search_volume"),
            "cpc": fields["cpc"] if "cpc" in fields else existing.get("cpc"),
            "volume_status": fields.get("volume_status")
            or existing.get("volume_status")
            or ("available" if (fields.get("search_volume") if "search_volume" in fields else existing.get("search_volume")) is not None else "unavailable"),
            "cpc_status": fields.get("cpc_status")
            or existing.get("cpc_status")
            or ("available" if (fields.get("cpc") if "cpc" in fields else existing.get("cpc")) is not None else "unavailable"),
            "calculated_at": fields.get("calculated_at") or _now(),
            "created_at": existing.get("created_at") or _now(),
            "updated_at": _now(),
        }
        self.metrics[keyword_id] = record
        return deepcopy(record)

    async def upsert_volume_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        existing = self.metrics.get(keyword_id, {})
        record = await self.upsert_metrics(
            keyword_id,
            difficulty=existing.get("difficulty"),
            difficulty_method=existing.get("difficulty_method"),
            difficulty_signals=existing.get("difficulty_signals") or {},
            search_volume=fields.get("search_volume"),
            cpc=fields.get("cpc"),
            volume_status=fields.get("volume_status") or "available",
            cpc_status=fields.get("cpc_status") or "available",
            calculated_at=fields.get("calculated_at"),
        )
        keyword = self.keywords.get(keyword_id)
        if keyword:
            keyword["search_volume"] = fields.get("search_volume")
            keyword["cpc"] = fields.get("cpc")
            keyword["updated_at"] = _now()
        return record

    async def upsert_source(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        records = self.sources.setdefault(keyword_id, [])
        for existing in records:
            if existing.get("page_id") == fields.get("page_id") and existing.get(
                "source_field"
            ) == fields.get("source_field"):
                existing["occurrence_count"] = fields.get("occurrence_count") or existing.get(
                    "occurrence_count"
                )
                existing["weight"] = fields.get("weight") or existing.get("weight")
                return deepcopy(existing)
        record = {
            "id": _id(),
            "keyword_id": keyword_id,
            "page_id": fields.get("page_id"),
            "url_id": fields.get("url_id"),
            "domain_id": fields.get("domain_id"),
            "source_url": fields.get("source_url") or fields.get("url"),
            "source_field": fields.get("source_field"),
            "occurrence_count": fields.get("occurrence_count") or 1,
            "weight": fields.get("weight") or 1,
            "created_at": _now(),
        }
        records.append(record)
        return deepcopy(record)

    async def list_sources(self, keyword_id: str) -> list[dict[str, Any]]:
        return deepcopy(self.sources.get(keyword_id, []))

    async def upsert_suggestion(self, **fields: Any) -> dict[str, Any]:
        for existing in self.suggestions:
            if (
                existing.get("normalized_seed") == fields.get("normalized_seed")
                and existing.get("suggested_keyword_id") == fields.get("suggested_keyword_id")
                and existing.get("market") == fields.get("market")
            ):
                existing.update(fields)
                return deepcopy(existing)
        record = {"id": _id(), "created_at": _now(), **fields}
        self.suggestions.append(record)
        return deepcopy(record)

    async def upsert_intent(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        record = {
            "id": self.intents.get(keyword_id, {}).get("id") or _id(),
            "keyword_id": keyword_id,
            "intent": fields.get("intent"),
            "confidence": fields.get("confidence"),
            "method": fields.get("method"),
            "calculated_at": fields.get("calculated_at") or _now(),
        }
        self.intents[keyword_id] = record
        return deepcopy(record)

    async def replace_clusters(
        self, market: str, clusters: list[dict[str, Any]], parent_topics: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        old_ids = [
            cluster_id
            for cluster_id, cluster in self.clusters.items()
            if cluster.get("market") == market
        ]
        for cluster_id in old_ids:
            self.clusters.pop(cluster_id, None)
            self.topics.pop(cluster_id, None)
        self.assignments = {
            keyword_id: assignment
            for keyword_id, assignment in self.assignments.items()
            if assignment.get("cluster_id") not in old_ids
        }
        stored: list[dict[str, Any]] = []
        topic_by_key = {item.get("cluster_key"): item for item in parent_topics}
        for cluster in clusters:
            cluster_id = _id()
            record = {
                "id": cluster_id,
                "cluster_key": cluster["cluster_key"],
                "label": cluster.get("label"),
                "market": market,
                "method": cluster.get("method"),
                "threshold": cluster.get("threshold"),
                "created_at": _now(),
                "updated_at": _now(),
            }
            self.clusters[cluster_id] = record
            topic = topic_by_key.get(cluster["cluster_key"]) or {}
            self.topics[cluster_id] = {
                "id": _id(),
                "cluster_id": cluster_id,
                "topic": topic.get("topic") or cluster.get("label"),
                "method": topic.get("method"),
                "calculated_at": topic.get("calculated_at") or _now(),
            }
            members = []
            for member in cluster.get("keywords") or []:
                keyword_id = str(member.get("id"))
                assignment = {
                    "id": _id(),
                    "cluster_id": cluster_id,
                    "keyword_id": keyword_id,
                    "similarity_score": member.get("similarity_score"),
                    "assigned_at": _now(),
                }
                self.assignments[keyword_id] = assignment
                members.append({**member, "assignment": assignment})
            stored.append({**record, "keywords": members, "parent_topic": deepcopy(self.topics[cluster_id])})
        return stored

    async def list_clusters(self, market: str) -> list[dict[str, Any]]:
        results = []
        for cluster in self.clusters.values():
            if cluster.get("market") != market:
                continue
            members = []
            for keyword_id, assignment in self.assignments.items():
                if assignment.get("cluster_id") != cluster["id"]:
                    continue
                keyword = self.keywords.get(keyword_id)
                if keyword:
                    members.append({**deepcopy(keyword), "assignment": deepcopy(assignment)})
            results.append(
                {
                    **deepcopy(cluster),
                    "keywords": members,
                    "parent_topic": deepcopy(self.topics.get(cluster["id"])),
                }
            )
        results.sort(key=lambda item: item.get("label") or "")
        return results

    async def list_topics(self, market: str) -> list[dict[str, Any]]:
        clusters = await self.list_clusters(market)
        return [
            {
                **(cluster.get("parent_topic") or {}),
                "cluster_id": cluster.get("id"),
                "cluster_key": cluster.get("cluster_key"),
                "cluster_label": cluster.get("label"),
            }
            for cluster in clusters
        ]

    async def add_history(
        self, action: str, payload: dict[str, Any], summary: dict[str, Any]
    ) -> dict[str, Any]:
        record = {
            "id": _id(),
            "action": action,
            "input_payload": payload,
            "result_summary": summary,
            "created_at": _now(),
        }
        self.history.append(record)
        return deepcopy(record)

    async def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        return deepcopy(list(reversed(self.history[-limit:])))

    async def crawler_ids_exist(self) -> bool:
        return True


def _uuid_list(values: list[Any]) -> list[str]:
    return [str(value) for value in values if value is not None]


def _metric_sql(
    column: str,
    minimum: Any,
    maximum: Any,
    *,
    treat_null_as_zero: bool,
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if minimum is None and maximum is None:
        return clauses, params
    expr = f"COALESCE({column}, 0)" if treat_null_as_zero else column
    if not treat_null_as_zero:
        clauses.append(f"{column} IS NOT NULL")
    if minimum is not None:
        clauses.append(f"{expr} >= %s")
        params.append(minimum)
    if maximum is not None:
        clauses.append(f"{expr} <= %s")
        params.append(maximum)
    return clauses, params


class PostgresKeywordRepository:
    """PostgreSQL persistence using the existing shared connection helper."""

    def __init__(self) -> None:
        self._tables_ready = False
        self._crawler_ids_exist = False

    async def _run(self, fn, *args, **kwargs):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except KeywordRepositoryError:
            raise
        except Exception as exc:
            raise KeywordRepositoryError(str(exc)) from exc

    def _fetchone(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                row = cur.fetchone()
        return serialize_row(row)

    def _fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
        return [serialize_row(row) or {} for row in rows]

    def _execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)

    async def tables_ready(self) -> bool:
        if self._tables_ready:
            return True
        row = await self._run(
            self._fetchone,
            """
            SELECT COUNT(*) AS count
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'ke_keywords'
            """,
        )
        self._tables_ready = bool(row and int(row["count"]) > 0)
        return self._tables_ready

    async def upsert_keyword(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_keywords (
                keyword, normalized_keyword, market, language, source, search_volume, cpc
            ) VALUES (%s, %s, %s, %s, %s, NULL, NULL)
            ON CONFLICT (normalized_keyword, market, language) DO UPDATE SET
                keyword = EXCLUDED.keyword,
                updated_at = NOW()
            RETURNING *
            """,
            (
                fields.get("keyword") or fields["normalized_keyword"],
                fields["normalized_keyword"],
                fields.get("market") or "default",
                fields.get("language") or "en",
                fields.get("source") or "manual",
            ),
        )
        if not row:
            raise KeywordRepositoryError("Failed to save keyword")
        return row

    async def get_keyword(self, keyword_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM ke_keywords WHERE id = %s", (keyword_id,))

    async def get_keyword_by_normalized(
        self, normalized: str, market: str, language: str
    ) -> dict[str, Any] | None:
        return await self._run(
            self._fetchone,
            """
            SELECT * FROM ke_keywords
            WHERE normalized_keyword = %s AND market = %s AND language = %s
            """,
            (normalized, market, language),
        )

    def _hydrate_many_sync(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not records:
            return []
        ids = _uuid_list([record.get("id") for record in records])
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM ke_keyword_metrics WHERE keyword_id = ANY(%s::uuid[])",
                    (ids,),
                )
                metrics = {
                    str(row["keyword_id"]): serialize_row(row)
                    for row in cur.fetchall()
                }
                cur.execute(
                    "SELECT * FROM ke_search_intents WHERE keyword_id = ANY(%s::uuid[])",
                    (ids,),
                )
                intents = {
                    str(row["keyword_id"]): serialize_row(row)
                    for row in cur.fetchall()
                }
                cur.execute(
                    """
                    SELECT * FROM ke_keyword_sources
                    WHERE keyword_id = ANY(%s::uuid[])
                    ORDER BY created_at
                    """,
                    (ids,),
                )
                sources: dict[str, list[dict[str, Any]]] = {keyword_id: [] for keyword_id in ids}
                for row in cur.fetchall():
                    sources.setdefault(str(row["keyword_id"]), []).append(serialize_row(row) or {})
                cur.execute(
                    "SELECT * FROM ke_cluster_assignments WHERE keyword_id = ANY(%s::uuid[])",
                    (ids,),
                )
                assignments = {
                    str(row["keyword_id"]): serialize_row(row)
                    for row in cur.fetchall()
                }
                cluster_ids = _uuid_list(
                    [assignment.get("cluster_id") for assignment in assignments.values() if assignment]
                )
                clusters: dict[str, dict[str, Any] | None] = {}
                topics: dict[str, dict[str, Any] | None] = {}
                if cluster_ids:
                    cur.execute(
                        "SELECT * FROM ke_clusters WHERE id = ANY(%s::uuid[])",
                        (cluster_ids,),
                    )
                    clusters = {str(row["id"]): serialize_row(row) for row in cur.fetchall()}
                    cur.execute(
                        "SELECT * FROM ke_parent_topics WHERE cluster_id = ANY(%s::uuid[])",
                        (cluster_ids,),
                    )
                    topics = {str(row["cluster_id"]): serialize_row(row) for row in cur.fetchall()}
        hydrated = []
        for record in records:
            keyword_id = str(record["id"])
            assignment = assignments.get(keyword_id)
            cluster_id = str(assignment["cluster_id"]) if assignment else None
            hydrated.append(
                {
                    **record,
                    "metrics": metrics.get(keyword_id),
                    "intent": intents.get(keyword_id),
                    "sources": sources.get(keyword_id) or [],
                    "cluster": clusters.get(cluster_id) if cluster_id else None,
                    "cluster_assignment": assignment,
                    "parent_topic": topics.get(cluster_id) if cluster_id else None,
                }
            )
        return hydrated

    async def hydrate_keyword(self, keyword_id: str) -> dict[str, Any] | None:
        record = await self.get_keyword(keyword_id)
        if not record:
            return None
        rows = await self._run(self._hydrate_many_sync, [record])
        return rows[0] if rows else None

    async def hydrate_keywords(self, keyword_ids: list[str]) -> list[dict[str, Any]]:
        ids = _uuid_list(keyword_ids)
        if not ids:
            return []
        records = await self._run(
            self._fetchall,
            "SELECT * FROM ke_keywords WHERE id = ANY(%s::uuid[])",
            (ids,),
        )
        by_id = {str(row["id"]): row for row in records}
        ordered = [by_id[keyword_id] for keyword_id in ids if keyword_id in by_id]
        return await self._run(self._hydrate_many_sync, ordered)

    def _list_filters(self, filters: dict[str, Any]) -> tuple[str, list[Any]]:
        clauses = ["1=1"]
        params: list[Any] = []
        if filters.get("q"):
            clauses.append("(k.keyword ILIKE %s OR k.normalized_keyword ILIKE %s)")
            like = f"%{filters['q']}%"
            params.extend([like, like])
        if filters.get("market"):
            clauses.append("k.market = %s")
            params.append(filters["market"])
        if filters.get("language"):
            clauses.append("k.language = %s")
            params.append(filters["language"])
        if filters.get("source"):
            clauses.append("k.source = %s")
            params.append(filters["source"])
        if filters.get("intent"):
            clauses.append("i.intent = %s")
            params.append(filters["intent"])
        if filters.get("cluster_id"):
            clauses.append("a.cluster_id = %s")
            params.append(filters["cluster_id"])
        difficulty_clauses, difficulty_params = _metric_sql(
            "m.difficulty",
            filters.get("min_difficulty"),
            filters.get("max_difficulty"),
            treat_null_as_zero=False,
        )
        volume_clauses, volume_params = _metric_sql(
            "COALESCE(m.search_volume, k.search_volume)",
            filters.get("min_volume"),
            filters.get("max_volume"),
            treat_null_as_zero=bool(filters.get("treat_null_as_zero")),
        )
        cpc_clauses, cpc_params = _metric_sql(
            "COALESCE(m.cpc, k.cpc)",
            filters.get("min_cpc"),
            filters.get("max_cpc"),
            treat_null_as_zero=bool(filters.get("treat_null_as_zero")),
        )
        clauses.extend(difficulty_clauses)
        clauses.extend(volume_clauses)
        clauses.extend(cpc_clauses)
        params.extend(difficulty_params)
        params.extend(volume_params)
        params.extend(cpc_params)
        return " AND ".join(clauses), params

    def _list_keywords_sync(self, filters: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
        where, params = self._list_filters(filters)
        offset = int(filters.get("offset") or 0)
        limit = int(filters.get("limit") or 50)
        joins = """
            FROM ke_keywords k
            LEFT JOIN ke_keyword_metrics m ON m.keyword_id = k.id
            LEFT JOIN ke_search_intents i ON i.keyword_id = k.id
            LEFT JOIN ke_cluster_assignments a ON a.keyword_id = k.id
        """
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS count {joins} WHERE {where}", tuple(params))
                total_row = cur.fetchone() or {}
                total = int(total_row.get("count") or 0)
                cur.execute(
                    f"SELECT k.* {joins} WHERE {where} ORDER BY k.normalized_keyword LIMIT %s OFFSET %s",
                    tuple([*params, limit, offset]),
                )
                rows = [serialize_row(row) or {} for row in cur.fetchall()]
        return self._hydrate_many_sync(rows), total

    async def list_keywords(self, **filters: Any) -> tuple[list[dict[str, Any]], int]:
        return await self._run(self._list_keywords_sync, filters)

    async def list_all_keywords(self, market: str, language: str) -> list[dict[str, Any]]:
        rows = await self._run(
            self._fetchall,
            """
            SELECT * FROM ke_keywords
            WHERE market = %s AND language = %s
            ORDER BY normalized_keyword
            """,
            (market, language),
        )
        return await self._run(self._hydrate_many_sync, rows)

    async def begin_keyword_write(
        self,
        *,
        keyword: str,
        normalized_keyword: str,
        market: str,
        language: str,
        source: str,
        sources: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        def _write() -> tuple[dict[str, Any], list[dict[str, Any]]]:
            with module_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ke_keywords (
                            keyword, normalized_keyword, market, language, source, search_volume, cpc
                        ) VALUES (%s, %s, %s, %s, %s, NULL, NULL)
                        ON CONFLICT (normalized_keyword, market, language) DO UPDATE SET
                            keyword = EXCLUDED.keyword,
                            updated_at = NOW()
                        RETURNING *
                        """,
                        (keyword, normalized_keyword, market, language, source),
                    )
                    saved = serialize_row(cur.fetchone())
                    if not saved:
                        raise KeywordRepositoryError("Failed to save keyword")
                    for source_page in sources:
                        if not source_page.get("page_id"):
                            continue
                        cur.execute(
                            """
                            INSERT INTO ke_keyword_sources (
                                keyword_id, page_id, url_id, domain_id, source_url, source_field,
                                occurrence_count, weight
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (keyword_id, page_id, source_field) DO UPDATE SET
                                occurrence_count = EXCLUDED.occurrence_count,
                                weight = EXCLUDED.weight,
                                source_url = EXCLUDED.source_url
                            """,
                            (
                                saved["id"],
                                source_page.get("page_id"),
                                source_page.get("url_id"),
                                source_page.get("domain_id"),
                                source_page.get("source_url") or source_page.get("url"),
                                source_page.get("source_field"),
                                source_page.get("occurrence_count") or 1,
                                source_page.get("weight") or 1,
                            ),
                        )
                    cur.execute(
                        "SELECT * FROM ke_keyword_sources WHERE keyword_id = %s ORDER BY created_at",
                        (saved["id"],),
                    )
                    stored_sources = [serialize_row(row) or {} for row in cur.fetchall()]
            return saved, stored_sources

        return await self._run(_write)

    async def finish_keyword_write(
        self,
        keyword_id: str,
        *,
        intent: dict[str, Any],
        metrics: dict[str, Any],
        record: dict[str, Any],
    ) -> dict[str, Any]:
        def _finish() -> dict[str, Any]:
            with module_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ke_search_intents (keyword_id, intent, confidence, method, calculated_at)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (keyword_id) DO UPDATE SET
                            intent = EXCLUDED.intent,
                            confidence = EXCLUDED.confidence,
                            method = EXCLUDED.method,
                            calculated_at = EXCLUDED.calculated_at
                        """,
                        (
                            keyword_id,
                            intent.get("intent"),
                            intent.get("confidence"),
                            intent.get("method"),
                            intent.get("calculated_at"),
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO ke_keyword_metrics (
                            keyword_id, difficulty, difficulty_method, difficulty_signals,
                            search_volume, cpc, volume_status, cpc_status, calculated_at
                        ) VALUES (%s, %s, %s, %s::jsonb, NULL, NULL, 'unavailable', 'unavailable', %s)
                        ON CONFLICT (keyword_id) DO UPDATE SET
                            difficulty = EXCLUDED.difficulty,
                            difficulty_method = EXCLUDED.difficulty_method,
                            difficulty_signals = EXCLUDED.difficulty_signals,
                            calculated_at = EXCLUDED.calculated_at,
                            updated_at = NOW()
                        """,
                        (
                            keyword_id,
                            metrics.get("difficulty"),
                            metrics.get("difficulty_method"),
                            json.dumps(metrics.get("difficulty_signals") or {}),
                            metrics.get("calculated_at"),
                        ),
                    )
            hydrated = self._hydrate_many_sync([record])
            return hydrated[0] if hydrated else record

        return await self._run(_finish)

    async def save_analysis(
        self,
        *,
        keyword: str,
        normalized_keyword: str,
        market: str,
        language: str,
        source: str,
        sources: list[dict[str, Any]],
        intent: dict[str, Any],
        metrics: dict[str, Any],
    ) -> dict[str, Any]:
        def _save() -> dict[str, Any]:
            with module_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ke_keywords (
                            keyword, normalized_keyword, market, language, source, search_volume, cpc
                        ) VALUES (%s, %s, %s, %s, %s, NULL, NULL)
                        ON CONFLICT (normalized_keyword, market, language) DO UPDATE SET
                            keyword = EXCLUDED.keyword,
                            updated_at = NOW()
                        RETURNING *
                        """,
                        (keyword, normalized_keyword, market, language, source),
                    )
                    saved = serialize_row(cur.fetchone())
                    if not saved:
                        raise KeywordRepositoryError("Failed to save keyword")
                    keyword_id = saved["id"]
                    source_rows = []
                    seen_sources: set[tuple[Any, Any]] = set()
                    for source_page in sources:
                        page_id = source_page.get("page_id")
                        source_field = source_page.get("source_field")
                        key = (page_id, source_field)
                        if not page_id or key in seen_sources:
                            continue
                        seen_sources.add(key)
                        source_rows.append(
                            (
                                keyword_id,
                                page_id,
                                source_page.get("url_id"),
                                source_page.get("domain_id"),
                                source_page.get("source_url") or source_page.get("url"),
                                source_field,
                                source_page.get("occurrence_count") or 1,
                                source_page.get("weight") or 1,
                            )
                        )
                    if source_rows:
                        cur.executemany(
                            """
                            INSERT INTO ke_keyword_sources (
                                keyword_id, page_id, url_id, domain_id, source_url, source_field,
                                occurrence_count, weight
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (keyword_id, page_id, source_field) DO UPDATE SET
                                occurrence_count = EXCLUDED.occurrence_count,
                                weight = EXCLUDED.weight,
                                source_url = EXCLUDED.source_url
                            """,
                            source_rows,
                        )
                    cur.execute(
                        """
                        INSERT INTO ke_search_intents (keyword_id, intent, confidence, method, calculated_at)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (keyword_id) DO UPDATE SET
                            intent = EXCLUDED.intent,
                            confidence = EXCLUDED.confidence,
                            method = EXCLUDED.method,
                            calculated_at = EXCLUDED.calculated_at
                        """,
                        (
                            keyword_id,
                            intent.get("intent"),
                            intent.get("confidence"),
                            intent.get("method"),
                            intent.get("calculated_at"),
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO ke_keyword_metrics (
                            keyword_id, difficulty, difficulty_method, difficulty_signals,
                            search_volume, cpc, volume_status, cpc_status, calculated_at
                        ) VALUES (%s, %s, %s, %s::jsonb, NULL, NULL, 'unavailable', 'unavailable', %s)
                        ON CONFLICT (keyword_id) DO UPDATE SET
                            difficulty = EXCLUDED.difficulty,
                            difficulty_method = EXCLUDED.difficulty_method,
                            difficulty_signals = EXCLUDED.difficulty_signals,
                            calculated_at = EXCLUDED.calculated_at,
                            updated_at = NOW()
                        """,
                        (
                            keyword_id,
                            metrics.get("difficulty"),
                            metrics.get("difficulty_method"),
                            json.dumps(metrics.get("difficulty_signals") or {}),
                            metrics.get("calculated_at"),
                        ),
                    )
            return {
                **saved,
                "intent": intent,
                "metrics": metrics,
                "sources": sources,
            }

        return await self._run(_save)

    async def delete_keyword(self, keyword_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM ke_keywords WHERE id = %s RETURNING id",
            (keyword_id,),
        )
        return bool(row)

    async def upsert_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_keyword_metrics (
                keyword_id, difficulty, difficulty_method, difficulty_signals,
                search_volume, cpc, volume_status, cpc_status, calculated_at
            ) VALUES (%s, %s, %s, %s::jsonb, NULL, NULL, 'unavailable', 'unavailable', %s)
            ON CONFLICT (keyword_id) DO UPDATE SET
                difficulty = EXCLUDED.difficulty,
                difficulty_method = EXCLUDED.difficulty_method,
                difficulty_signals = EXCLUDED.difficulty_signals,
                calculated_at = EXCLUDED.calculated_at,
                updated_at = NOW()
            RETURNING *
            """,
            (
                keyword_id,
                fields.get("difficulty"),
                fields.get("difficulty_method"),
                json.dumps(fields.get("difficulty_signals") or {}),
                fields.get("calculated_at"),
            ),
        )
        return row or {}

    async def upsert_volume_metrics(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_keyword_metrics (
                keyword_id, search_volume, cpc, volume_status, cpc_status, calculated_at
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (keyword_id) DO UPDATE SET
                search_volume = EXCLUDED.search_volume,
                cpc = EXCLUDED.cpc,
                volume_status = EXCLUDED.volume_status,
                cpc_status = EXCLUDED.cpc_status,
                calculated_at = EXCLUDED.calculated_at,
                updated_at = NOW()
            RETURNING *
            """,
            (
                keyword_id,
                fields.get("search_volume"),
                fields.get("cpc"),
                fields.get("volume_status") or "available",
                fields.get("cpc_status") or "available",
                fields.get("calculated_at"),
            ),
        )
        await self._run(
            self._fetchone,
            "UPDATE ke_keywords SET search_volume = %s, cpc = %s, updated_at = NOW() WHERE id = %s RETURNING id",
            (fields.get("search_volume"), fields.get("cpc"), keyword_id),
        )
        return row or {}

    async def upsert_source(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_keyword_sources (
                keyword_id, page_id, url_id, domain_id, source_url, source_field,
                occurrence_count, weight
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (keyword_id, page_id, source_field) DO UPDATE SET
                occurrence_count = EXCLUDED.occurrence_count,
                weight = EXCLUDED.weight,
                source_url = EXCLUDED.source_url
            RETURNING *
            """,
            (
                keyword_id,
                fields.get("page_id"),
                fields.get("url_id"),
                fields.get("domain_id"),
                fields.get("source_url") or fields.get("url"),
                fields.get("source_field"),
                fields.get("occurrence_count") or 1,
                fields.get("weight") or 1,
            ),
        )
        return row or {}

    async def list_sources(self, keyword_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM ke_keyword_sources WHERE keyword_id = %s ORDER BY created_at",
            (keyword_id,),
        )

    async def upsert_suggestion(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_keyword_suggestions (
                seed_keyword, normalized_seed, suggested_keyword_id, relevance_score, method, market
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (normalized_seed, suggested_keyword_id, market) DO UPDATE SET
                relevance_score = EXCLUDED.relevance_score,
                method = EXCLUDED.method,
                seed_keyword = EXCLUDED.seed_keyword
            RETURNING *
            """,
            (
                fields.get("seed_keyword"),
                fields.get("normalized_seed"),
                fields.get("suggested_keyword_id"),
                fields.get("relevance_score"),
                fields.get("method"),
                fields.get("market") or "default",
            ),
        )
        return row or {}

    async def upsert_intent(self, keyword_id: str, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_search_intents (keyword_id, intent, confidence, method, calculated_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (keyword_id) DO UPDATE SET
                intent = EXCLUDED.intent,
                confidence = EXCLUDED.confidence,
                method = EXCLUDED.method,
                calculated_at = EXCLUDED.calculated_at
            RETURNING *
            """,
            (
                keyword_id,
                fields.get("intent"),
                fields.get("confidence"),
                fields.get("method"),
                fields.get("calculated_at"),
            ),
        )
        return row or {}

    async def replace_clusters(
        self, market: str, clusters: list[dict[str, Any]], parent_topics: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        def _replace() -> list[dict[str, Any]]:
            stored: list[dict[str, Any]] = []
            topic_by_key = {item.get("cluster_key"): item for item in parent_topics}
            with module_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT id FROM ke_clusters WHERE market = %s", (market,))
                    old_ids = [str(row["id"]) for row in cur.fetchall()]
                    if old_ids:
                        cur.execute(
                            "DELETE FROM ke_cluster_assignments WHERE cluster_id = ANY(%s::uuid[])",
                            (old_ids,),
                        )
                        cur.execute(
                            "DELETE FROM ke_parent_topics WHERE cluster_id = ANY(%s::uuid[])",
                            (old_ids,),
                        )
                        cur.execute("DELETE FROM ke_clusters WHERE market = %s", (market,))
                    for cluster in clusters:
                        cur.execute(
                            """
                            INSERT INTO ke_clusters (cluster_key, label, market, method, threshold)
                            VALUES (%s, %s, %s, %s, %s)
                            RETURNING *
                            """,
                            (
                                cluster["cluster_key"],
                                cluster.get("label"),
                                market,
                                cluster.get("method"),
                                cluster.get("threshold"),
                            ),
                        )
                        record = serialize_row(cur.fetchone()) or {}
                        topic = topic_by_key.get(cluster["cluster_key"]) or {}
                        cur.execute(
                            """
                            INSERT INTO ke_parent_topics (cluster_id, topic, method, calculated_at)
                            VALUES (%s, %s, %s, NOW())
                            RETURNING *
                            """,
                            (
                                record["id"],
                                topic.get("topic") or cluster.get("label"),
                                topic.get("method"),
                            ),
                        )
                        topic_row = serialize_row(cur.fetchone())
                        members = []
                        for member in cluster.get("keywords") or []:
                            if not member.get("id"):
                                continue
                            cur.execute(
                                """
                                INSERT INTO ke_cluster_assignments (
                                    cluster_id, keyword_id, similarity_score
                                ) VALUES (%s, %s, %s)
                                RETURNING *
                                """,
                                (
                                    record["id"],
                                    member.get("id"),
                                    member.get("similarity_score"),
                                ),
                            )
                            assignment = serialize_row(cur.fetchone())
                            members.append({**member, "assignment": assignment})
                        stored.append({**record, "keywords": members, "parent_topic": topic_row})
                conn.commit()
            return stored

        return await self._run(_replace)

    def _list_clusters_sync(self, market: str) -> list[dict[str, Any]]:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM ke_clusters WHERE market = %s ORDER BY label",
                    (market,),
                )
                clusters = [serialize_row(row) or {} for row in cur.fetchall()]
                if not clusters:
                    return []
                cluster_ids = _uuid_list([cluster.get("id") for cluster in clusters])
                cur.execute(
                    """
                    SELECT ke_keywords.*, ke_cluster_assignments.similarity_score,
                           ke_cluster_assignments.cluster_id
                    FROM ke_cluster_assignments
                    JOIN ke_keywords ON ke_keywords.id = ke_cluster_assignments.keyword_id
                    WHERE ke_cluster_assignments.cluster_id = ANY(%s::uuid[])
                    ORDER BY ke_keywords.normalized_keyword
                    """,
                    (cluster_ids,),
                )
                members_by_cluster: dict[str, list[dict[str, Any]]] = {
                    str(cluster["id"]): [] for cluster in clusters
                }
                for row in cur.fetchall():
                    serialized = serialize_row(row) or {}
                    cluster_id = str(serialized.pop("cluster_id", "") or "")
                    members_by_cluster.setdefault(cluster_id, []).append(serialized)
                cur.execute(
                    "SELECT * FROM ke_parent_topics WHERE cluster_id = ANY(%s::uuid[])",
                    (cluster_ids,),
                )
                topics = {
                    str(row["cluster_id"]): serialize_row(row) for row in cur.fetchall()
                }
        return [
            {
                **cluster,
                "keywords": members_by_cluster.get(str(cluster["id"])) or [],
                "parent_topic": topics.get(str(cluster["id"])),
            }
            for cluster in clusters
        ]

    async def list_clusters(self, market: str) -> list[dict[str, Any]]:
        return await self._run(self._list_clusters_sync, market)

    async def list_topics(self, market: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            """
            SELECT ke_parent_topics.*, ke_clusters.cluster_key, ke_clusters.label AS cluster_label
            FROM ke_parent_topics
            JOIN ke_clusters ON ke_clusters.id = ke_parent_topics.cluster_id
            WHERE ke_clusters.market = %s
            ORDER BY ke_parent_topics.topic
            """,
            (market,),
        )

    async def add_history(
        self, action: str, payload: dict[str, Any], summary: dict[str, Any]
    ) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO ke_analysis_history (action, input_payload, result_summary)
            VALUES (%s, %s::jsonb, %s::jsonb)
            RETURNING *
            """,
            (action, json.dumps(payload, default=str), json.dumps(summary, default=str)),
        )
        return row or {}

    async def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM ke_analysis_history ORDER BY created_at DESC LIMIT %s",
            (limit,),
        )

    async def crawler_ids_exist(self) -> bool:
        if self._crawler_ids_exist:
            return True
        row = await self._run(
            self._fetchone,
            """
            SELECT COUNT(*) AS count
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'pages'
            """,
        )
        self._crawler_ids_exist = bool(row and int(row["count"]) > 0)
        return self._crawler_ids_exist


_repository: KeywordRepository | None = None


def get_keyword_repository() -> KeywordRepository:
    """Return the Module 01 repository for the current runtime."""
    global _repository
    if _repository is None:
        if memory_store_enabled():
            _repository = MemoryKeywordRepository()
        else:
            _repository = PostgresKeywordRepository()
    return _repository


def set_keyword_repository(repository: KeywordRepository) -> None:
    global _repository
    _repository = repository


def reset_keyword_repository() -> MemoryKeywordRepository:
    repository = MemoryKeywordRepository()
    set_keyword_repository(repository)
    return repository
