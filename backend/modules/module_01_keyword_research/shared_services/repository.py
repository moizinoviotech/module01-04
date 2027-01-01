"""Persistence for Module 01 Keyword Research records."""
from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from modules.module_01_keyword_research.shared_services.db import module_connection
from shared.crawler.store import memory_store_enabled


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


class ModuleRepositoryError(RuntimeError):
    """Raised when Module 01 persistence fails."""


class MemoryModuleRepository:
    """In-memory Module 01 store used by tests."""

    def __init__(self) -> None:
        self.rank_projects: dict[str, dict[str, Any]] = {}
        self.tracked_keywords: dict[str, dict[str, Any]] = {}
        self.competitors: dict[str, dict[str, Any]] = {}
        self.rankings: list[dict[str, Any]] = []
        self.alerts: dict[str, dict[str, Any]] = {}
        self.alert_events: list[dict[str, Any]] = []
        self.lists: dict[str, dict[str, Any]] = {}
        self.list_items: list[dict[str, Any]] = []
        self.strategies: dict[str, dict[str, Any]] = {}
        self.strategy_clusters: dict[str, dict[str, Any]] = {}
        self.strategy_items: list[dict[str, Any]] = []
        self.metric_history: list[dict[str, Any]] = []
        self.personal_kd: list[dict[str, Any]] = []
        self.cannibal_cases: dict[str, dict[str, Any]] = {}
        self.cannibal_urls: list[dict[str, Any]] = []
        self.cannibal_history: list[dict[str, Any]] = []
        self.map_projects: dict[str, dict[str, Any]] = {}
        self.map_points: list[dict[str, Any]] = []
        self.map_results: list[dict[str, Any]] = []
        self.gsc_properties: dict[str, dict[str, Any]] = {}
        self.gsc_rows: list[dict[str, Any]] = []
        self.analytics_sites: dict[str, dict[str, Any]] = {}
        self.analytics_events: list[dict[str, Any]] = []
        self.funnels: dict[str, dict[str, Any]] = {}
        self.ga_rows: list[dict[str, Any]] = []
        self.ai_mentions: list[dict[str, Any]] = []

    async def tables_ready(self) -> bool:
        return True

    async def create_rank_project(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), "updated_at": _now(), **fields}
        self.rank_projects[record["id"]] = record
        return deepcopy(record)

    async def list_rank_projects(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.rank_projects.values() if item.get("user_id") == user_id]

    async def get_rank_project(self, project_id: str) -> dict[str, Any] | None:
        record = self.rank_projects.get(project_id)
        return deepcopy(record) if record else None

    async def update_rank_project(self, project_id: str, **fields: Any) -> dict[str, Any] | None:
        record = self.rank_projects.get(project_id)
        if not record:
            return None
        for key in ("name", "country", "city", "language", "search_engine", "device"):
            if key in fields and fields[key] is not None:
                record[key] = fields[key]
        if "city" in fields:
            record["city"] = fields.get("city") or None
        record["updated_at"] = _now()
        return deepcopy(record)

    async def delete_rank_project(self, project_id: str) -> bool:
        if project_id not in self.rank_projects:
            return False
        self.rank_projects.pop(project_id, None)
        self.tracked_keywords = {
            key: item for key, item in self.tracked_keywords.items() if item.get("project_id") != project_id
        }
        self.competitors = {
            key: item for key, item in self.competitors.items() if item.get("project_id") != project_id
        }
        self.rankings = [row for row in self.rankings if row.get("project_id") != project_id]
        alert_ids = {key for key, item in self.alerts.items() if item.get("project_id") == project_id}
        self.alerts = {key: item for key, item in self.alerts.items() if item.get("project_id") != project_id}
        self.alert_events = [
            event
            for event in self.alert_events
            if event.get("project_id") != project_id and str(event.get("alert_id") or "") not in alert_ids
        ]
        return True

    async def add_tracked_keyword(self, **fields: Any) -> dict[str, Any]:
        for item in self.tracked_keywords.values():
            if item["project_id"] == fields["project_id"] and item["normalized_keyword"] == fields["normalized_keyword"]:
                return deepcopy(item)
        record = {"id": _id(), "tags": fields.get("tags") or [], "created_at": _now(), **fields}
        self.tracked_keywords[record["id"]] = record
        return deepcopy(record)

    async def list_tracked_keywords(self, project_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.tracked_keywords.values() if item["project_id"] == project_id]

    async def add_competitor(self, project_id: str, domain: str) -> dict[str, Any]:
        for item in self.competitors.values():
            if item["project_id"] == project_id and item["domain"] == domain:
                return deepcopy(item)
        record = {"id": _id(), "project_id": project_id, "domain": domain, "created_at": _now()}
        self.competitors[record["id"]] = record
        return deepcopy(record)

    async def list_competitors(self, project_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.competitors.values() if item["project_id"] == project_id]

    async def delete_tracked_keyword(self, project_id: str, keyword_id: str) -> bool:
        record = self.tracked_keywords.get(keyword_id)
        if not record or record.get("project_id") != project_id:
            return False
        self.tracked_keywords.pop(keyword_id, None)
        self.rankings = [row for row in self.rankings if str(row.get("tracked_keyword_id")) != str(keyword_id)]
        for alert in self.alerts.values():
            if str(alert.get("tracked_keyword_id") or "") == str(keyword_id):
                alert["tracked_keyword_id"] = None
        self.alert_events = [event for event in self.alert_events if str(event.get("tracked_keyword_id") or "") != str(keyword_id)]
        return True

    async def delete_competitor(self, project_id: str, competitor_id: str) -> bool:
        record = self.competitors.get(competitor_id)
        if not record or record.get("project_id") != project_id:
            return False
        domain = record.get("domain")
        self.competitors.pop(competitor_id, None)
        self.rankings = [
            row
            for row in self.rankings
            if not (row.get("project_id") == project_id and row.get("domain") == domain)
        ]
        return True

    async def add_ranking(self, **fields: Any) -> dict[str, Any]:
        checked_at = fields.get("checked_at") or _now()
        record = {"id": _id(), "created_at": _now(), **fields, "checked_at": checked_at}
        self.rankings.append(record)
        return deepcopy(record)

    async def list_rankings(self, project_id: str) -> list[dict[str, Any]]:
        rows = [deepcopy(item) for item in self.rankings if item["project_id"] == project_id]
        indexed = list(enumerate(rows))
        indexed.sort(
            key=lambda pair: (
                pair[1].get("checked_at") or pair[1].get("created_at") or "",
                pair[1].get("created_at") or "",
                pair[0],
            ),
            reverse=True,
        )
        return [row for _, row in indexed]

    async def create_alert(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "enabled": True, "last_side": None, "created_at": _now(), **fields}
        self.alerts[record["id"]] = record
        return deepcopy(record)

    async def list_alerts(self, project_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.alerts.values() if item["project_id"] == project_id]

    async def update_alert(self, alert_id: str, **fields: Any) -> dict[str, Any] | None:
        record = self.alerts.get(alert_id)
        if not record:
            return None
        record.update(fields)
        return deepcopy(record)

    async def add_alert_event(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.alert_events.append(record)
        return deepcopy(record)

    async def list_alert_events(self, project_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.alert_events if item["project_id"] == project_id]

    async def create_list(self, user_id: str, name: str) -> dict[str, Any]:
        record = {"id": _id(), "user_id": user_id, "name": name, "created_at": _now(), "updated_at": _now()}
        self.lists[record["id"]] = record
        return deepcopy(record)

    async def list_lists(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.lists.values() if item["user_id"] == user_id]

    async def get_list(self, list_id: str) -> dict[str, Any] | None:
        record = self.lists.get(list_id)
        return deepcopy(record) if record else None

    async def rename_list(self, list_id: str, name: str) -> dict[str, Any] | None:
        record = self.lists.get(list_id)
        if not record:
            return None
        record["name"] = name
        record["updated_at"] = _now()
        return deepcopy(record)

    async def add_list_item(self, list_id: str, keyword_id: str) -> dict[str, Any]:
        for item in self.list_items:
            if item["list_id"] == list_id and item["keyword_id"] == keyword_id:
                return deepcopy(item)
        record = {"id": _id(), "list_id": list_id, "keyword_id": keyword_id, "created_at": _now()}
        self.list_items.append(record)
        return deepcopy(record)

    async def remove_list_item(self, list_id: str, keyword_id: str) -> bool:
        before = len(self.list_items)
        self.list_items = [
            item for item in self.list_items if not (item["list_id"] == list_id and item["keyword_id"] == keyword_id)
        ]
        return len(self.list_items) != before

    async def delete_list(self, list_id: str) -> bool:
        if list_id not in self.lists:
            return False
        self.lists.pop(list_id, None)
        self.list_items = [item for item in self.list_items if item["list_id"] != list_id]
        return True

    async def list_list_items(self, list_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.list_items if item["list_id"] == list_id]

    async def create_strategy(self, user_id: str, name: str) -> dict[str, Any]:
        record = {"id": _id(), "user_id": user_id, "name": name, "created_at": _now(), "updated_at": _now()}
        self.strategies[record["id"]] = record
        return deepcopy(record)

    async def list_strategies(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.strategies.values() if item["user_id"] == user_id]

    async def get_strategy(self, strategy_id: str) -> dict[str, Any] | None:
        record = self.strategies.get(strategy_id)
        return deepcopy(record) if record else None

    async def add_strategy_cluster(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.strategy_clusters[record["id"]] = record
        return deepcopy(record)

    async def list_strategy_clusters(self, strategy_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.strategy_clusters.values() if item["strategy_id"] == strategy_id]

    async def add_strategy_item(self, **fields: Any) -> dict[str, Any]:
        for item in self.strategy_items:
            if item["cluster_id"] == fields["cluster_id"] and item["keyword_id"] == fields["keyword_id"]:
                return deepcopy(item)
        record = {"id": _id(), "role": fields.get("role") or "supporting", "created_at": _now(), **fields}
        self.strategy_items.append(record)
        return deepcopy(record)

    async def move_strategy_item(self, keyword_id: str, from_cluster: str, to_cluster: str) -> dict[str, Any] | None:
        for item in self.strategy_items:
            if item["keyword_id"] == keyword_id and item["cluster_id"] == from_cluster:
                item["cluster_id"] = to_cluster
                return deepcopy(item)
        return None

    async def list_strategy_items(self, cluster_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.strategy_items if item["cluster_id"] == cluster_id]

    async def remove_strategy_item(self, cluster_id: str, keyword_id: str) -> bool:
        before = len(self.strategy_items)
        self.strategy_items = [
            item
            for item in self.strategy_items
            if not (item["cluster_id"] == cluster_id and item["keyword_id"] == keyword_id)
        ]
        return len(self.strategy_items) != before

    async def delete_strategy(self, strategy_id: str) -> bool:
        if strategy_id not in self.strategies:
            return False
        cluster_ids = {
            cluster_id
            for cluster_id, cluster in self.strategy_clusters.items()
            if cluster.get("strategy_id") == strategy_id
        }
        self.strategies.pop(strategy_id, None)
        self.strategy_clusters = {
            cluster_id: cluster
            for cluster_id, cluster in self.strategy_clusters.items()
            if cluster_id not in cluster_ids
        }
        self.strategy_items = [item for item in self.strategy_items if item["cluster_id"] not in cluster_ids]
        return True

    async def add_metric_history(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "observed_at": fields.get("observed_at") or _now(), **fields}
        self.metric_history.append(record)
        return deepcopy(record)

    async def list_metric_history(self, keyword_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.metric_history if item["keyword_id"] == keyword_id]

    async def save_personal_kd(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "calculated_at": _now(), **fields}
        self.personal_kd.append(record)
        return deepcopy(record)

    async def list_personal_kd(
        self, user_id: str | None, domain: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        records = [
            deepcopy(item)
            for item in self.personal_kd
            if (user_id is None or str(item.get("user_id")) == str(user_id))
            and (domain is None or item.get("domain") == domain)
        ]
        records.sort(key=lambda item: str(item.get("calculated_at") or ""), reverse=True)
        return records[:limit]

    async def upsert_cannibal_case(self, **fields: Any) -> dict[str, Any]:
        for case in self.cannibal_cases.values():
            if (
                case["domain"] == fields["domain"]
                and case["normalized_keyword"] == fields["normalized_keyword"]
                and str(case.get("user_id")) == str(fields.get("user_id"))
            ):
                case.update({key: value for key, value in fields.items() if key not in {"review_status", "notes"}})
                case["last_detected_at"] = _now()
                return deepcopy(case)
        record = {
            "id": _id(),
            "review_status": "open",
            "notes": None,
            "first_detected_at": _now(),
            "last_detected_at": _now(),
            **fields,
        }
        self.cannibal_cases[record["id"]] = record
        return deepcopy(record)

    async def replace_cannibal_urls(self, case_id: str, urls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        existing = {item["url"]: item for item in self.cannibal_urls if item["case_id"] == case_id}
        self.cannibal_urls = [item for item in self.cannibal_urls if item["case_id"] != case_id]
        stored = []
        for url in urls:
            previous = existing.get(url["url"])
            record = {
                "id": previous["id"] if previous else _id(),
                "case_id": case_id,
                "first_detected_at": previous["first_detected_at"] if previous else _now(),
                "last_detected_at": _now(),
                **url,
            }
            self.cannibal_urls.append(record)
            stored.append(deepcopy(record))
        return stored

    async def add_cannibal_history(self, case_id: str, snapshot: dict[str, Any]) -> dict[str, Any]:
        record = {"id": _id(), "case_id": case_id, "snapshot": snapshot, "detected_at": _now()}
        self.cannibal_history.append(record)
        return deepcopy(record)

    async def list_cannibal_cases(self, domain: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
        rows = list(self.cannibal_cases.values())
        if user_id:
            rows = [item for item in rows if str(item.get("user_id")) == str(user_id)]
        if domain:
            rows = [item for item in rows if item["domain"] == domain]
        return [deepcopy(item) for item in rows]

    async def get_cannibal_case(self, case_id: str) -> dict[str, Any] | None:
        record = self.cannibal_cases.get(case_id)
        return deepcopy(record) if record else None

    async def update_cannibal_case(self, case_id: str, **fields: Any) -> dict[str, Any] | None:
        record = self.cannibal_cases.get(case_id)
        if not record:
            return None
        record.update(fields)
        return deepcopy(record)

    async def list_cannibal_urls(self, case_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.cannibal_urls if item["case_id"] == case_id]

    async def list_cannibal_history(self, case_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.cannibal_history if item["case_id"] == case_id]

    async def list_cannibal_details(self, case_ids: list[str]) -> dict[str, dict[str, list[dict[str, Any]]]]:
        details: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for case_id in case_ids:
            details[str(case_id)] = {
                "competing_urls": await self.list_cannibal_urls(str(case_id)),
                "history": await self.list_cannibal_history(str(case_id)),
            }
        return details

    async def create_map_project(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), "updated_at": _now(), **fields}
        self.map_projects[record["id"]] = record
        return deepcopy(record)

    async def get_map_project(self, project_id: str) -> dict[str, Any] | None:
        record = self.map_projects.get(project_id)
        return deepcopy(record) if record else None

    async def list_map_projects(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.map_projects.values() if item["user_id"] == user_id]

    async def add_map_point(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), **fields}
        self.map_points.append(record)
        return deepcopy(record)

    async def list_map_points(self, project_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.map_points if item["project_id"] == project_id]

    async def add_map_result(self, **fields: Any) -> dict[str, Any]:
        tracked_at = fields.get("tracked_at") or _now()
        record = {"id": _id(), **fields, "tracked_at": tracked_at}
        self.map_results.append(record)
        return deepcopy(record)

    async def list_map_results(self, project_id: str) -> list[dict[str, Any]]:
        rows = [deepcopy(item) for item in self.map_results if item["project_id"] == project_id]
        indexed = list(enumerate(rows))
        indexed.sort(
            key=lambda pair: (pair[1].get("tracked_at") or "", pair[0]),
            reverse=True,
        )
        return [row for _, row in indexed]

    async def upsert_gsc_property(self, user_id: str, property_url: str, status: str) -> dict[str, Any]:
        for item in self.gsc_properties.values():
            if item["user_id"] == user_id and item["property_url"] == property_url:
                item["connection_status"] = status
                return deepcopy(item)
        record = {
            "id": _id(),
            "user_id": user_id,
            "property_url": property_url,
            "connection_status": status,
            "last_total_clicks": None,
            "last_total_impressions": None,
            "created_at": _now(),
        }
        self.gsc_properties[record["id"]] = record
        return deepcopy(record)

    async def save_gsc_totals(self, property_id: str, totals: dict[str, Any] | None) -> dict[str, Any] | None:
        record = self.gsc_properties.get(property_id)
        if not record:
            return None
        if totals:
            record["last_total_clicks"] = totals.get("clicks")
            record["last_total_impressions"] = totals.get("impressions")
        return deepcopy(record)

    async def list_gsc_properties(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.gsc_properties.values() if item["user_id"] == user_id]

    async def add_gsc_row(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.gsc_rows.append(record)
        return deepcopy(record)

    async def list_gsc_rows(self, property_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.gsc_rows if item["property_id"] == property_id]

    async def replace_gsc_rows(self, property_id: str, source: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.gsc_rows = [
            item
            for item in self.gsc_rows
            if not (item.get("property_id") == property_id and item.get("source") == source)
        ]
        stored = []
        for row in rows:
            stored.append(await self.add_gsc_row(property_id=property_id, source=source, **row))
        return stored

    async def list_gsc_query_rows(self) -> list[dict[str, Any]]:
        return [
            deepcopy(item)
            for item in self.gsc_rows
            if item.get("query") and not item.get("page")
        ]

    async def create_analytics_site(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.analytics_sites[record["id"]] = record
        return deepcopy(record)

    async def list_analytics_sites(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.analytics_sites.values() if item["user_id"] == user_id]

    async def get_analytics_site(self, site_id: str) -> dict[str, Any] | None:
        record = self.analytics_sites.get(site_id)
        return deepcopy(record) if record else None

    async def add_analytics_event(self, **fields: Any) -> dict[str, Any]:
        occurred_at = fields.get("occurred_at") or _now()
        record = {"id": _id(), **fields, "occurred_at": occurred_at}
        self.analytics_events.append(record)
        return deepcopy(record)

    async def list_analytics_events(self, site_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.analytics_events if item["site_id"] == site_id]

    async def create_funnel(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.funnels[record["id"]] = record
        return deepcopy(record)

    async def list_funnels(self, site_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.funnels.values() if item["site_id"] == site_id]

    async def add_ga_row(self, **fields: Any) -> dict[str, Any]:
        record = {"id": _id(), "created_at": _now(), **fields}
        self.ga_rows.append(record)
        return deepcopy(record)

    async def list_ga_rows(self, site_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.ga_rows if item["site_id"] == site_id]

    async def replace_ga_rows(self, site_id: str, source: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.ga_rows = [
            item
            for item in self.ga_rows
            if not (item.get("site_id") == site_id and item.get("source") == source)
        ]
        stored = []
        for row in rows:
            stored.append(await self.add_ga_row(site_id=site_id, source=source, **row))
        return stored

    async def add_ai_mention(self, **fields: Any) -> dict[str, Any]:
        tracked_at = fields.get("tracked_at") or _now()
        record = {"id": _id(), **fields, "tracked_at": tracked_at}
        self.ai_mentions.append(record)
        return deepcopy(record)

    async def list_ai_mentions(self, user_id: str) -> list[dict[str, Any]]:
        return [deepcopy(item) for item in self.ai_mentions if item.get("user_id") == user_id]


class PostgresModuleRepository(MemoryModuleRepository):
    """PostgreSQL-backed repository.

    The in-memory methods are replaced with SQL for production use. Tests keep
    using MemoryModuleRepository.
    """

    def __init__(self) -> None:
        super().__init__()
        self._tables_ready = False

    async def _run(self, fn, *args, **kwargs):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except Exception as exc:
            raise ModuleRepositoryError(str(exc)) from exc

    def _fetchone(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                row = cur.fetchone()
        return _serialize(row) if row else None

    def _fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with module_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
        return [_serialize(row) for row in rows]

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
            WHERE table_schema = 'public' AND table_name = 'kr_rank_projects'
            """,
        )
        self._tables_ready = bool(row and int(row["count"]) > 0)
        return self._tables_ready

    async def create_rank_project(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_rank_projects (
                user_id, name, domain, country, city, language, search_engine, device
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["user_id"],
                fields["name"],
                fields["domain"],
                fields.get("country") or "US",
                fields.get("city"),
                fields.get("language") or "en",
                fields.get("search_engine") or "google",
                fields.get("device") or "desktop",
            ),
        )
        return row or fields

    async def list_rank_projects(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_rank_projects WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,),
        )

    async def get_rank_project(self, project_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_rank_projects WHERE id = %s", (project_id,))

    async def update_rank_project(self, project_id: str, **fields: Any) -> dict[str, Any] | None:
        current = await self.get_rank_project(project_id)
        if not current:
            return None
        city = fields["city"] if "city" in fields else current.get("city")
        row = await self._run(
            self._fetchone,
            """
            UPDATE kr_rank_projects
            SET name = %s,
                country = %s,
                city = %s,
                language = %s,
                search_engine = %s,
                device = %s,
                updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (
                fields.get("name") or current.get("name"),
                fields.get("country") or current.get("country") or "US",
                city or None,
                fields.get("language") or current.get("language") or "en",
                fields.get("search_engine") or current.get("search_engine") or "google",
                fields.get("device") or current.get("device") or "desktop",
                project_id,
            ),
        )
        return row

    async def delete_rank_project(self, project_id: str) -> bool:
        current = await self.get_rank_project(project_id)
        if not current:
            return False
        await self._run(self._execute, "DELETE FROM kr_alert_events WHERE project_id = %s", (project_id,))
        await self._run(self._execute, "DELETE FROM kr_alerts WHERE project_id = %s", (project_id,))
        await self._run(self._execute, "DELETE FROM kr_rankings WHERE project_id = %s", (project_id,))
        await self._run(self._execute, "DELETE FROM kr_competitors WHERE project_id = %s", (project_id,))
        await self._run(self._execute, "DELETE FROM kr_tracked_keywords WHERE project_id = %s", (project_id,))
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_rank_projects WHERE id = %s RETURNING id",
            (project_id,),
        )
        return bool(row)

    async def add_tracked_keyword(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_tracked_keywords (
                project_id, keyword_id, keyword, normalized_keyword, tags, group_name
            ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
            ON CONFLICT (project_id, normalized_keyword) DO UPDATE SET
                tags = EXCLUDED.tags,
                group_name = COALESCE(EXCLUDED.group_name, kr_tracked_keywords.group_name)
            RETURNING *
            """,
            (
                fields["project_id"],
                fields.get("keyword_id"),
                fields["keyword"],
                fields["normalized_keyword"],
                json.dumps(fields.get("tags") or []),
                fields.get("group_name"),
            ),
        )
        return row or fields

    async def list_tracked_keywords(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_tracked_keywords WHERE project_id = %s ORDER BY keyword",
            (project_id,),
        )

    async def add_competitor(self, project_id: str, domain: str) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_competitors (project_id, domain)
            VALUES (%s, %s)
            ON CONFLICT (project_id, domain) DO UPDATE SET domain = EXCLUDED.domain
            RETURNING *
            """,
            (project_id, domain),
        )
        return row or {"project_id": project_id, "domain": domain}

    async def list_competitors(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_competitors WHERE project_id = %s ORDER BY domain",
            (project_id,),
        )

    async def delete_tracked_keyword(self, project_id: str, keyword_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_tracked_keywords WHERE id = %s AND project_id = %s RETURNING id",
            (keyword_id, project_id),
        )
        return bool(row)

    async def delete_competitor(self, project_id: str, competitor_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_competitors WHERE id = %s AND project_id = %s RETURNING domain",
            (competitor_id, project_id),
        )
        if not row:
            return False
        await self._run(
            self._execute,
            "DELETE FROM kr_rankings WHERE project_id = %s AND domain = %s",
            (project_id, row.get("domain")),
        )
        return True

    async def add_ranking(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_rankings (
                project_id, tracked_keyword_id, domain, ranking_url, position, position_status,
                serp_features, featured_snippet, local_pack, country, city, language, device,
                search_engine, source, checked_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()))
            RETURNING *
            """,
            (
                fields["project_id"],
                fields["tracked_keyword_id"],
                fields["domain"],
                fields.get("ranking_url"),
                fields.get("position"),
                fields.get("position_status") or "unavailable",
                json.dumps(fields.get("serp_features") or []),
                fields.get("featured_snippet"),
                fields.get("local_pack"),
                fields.get("country"),
                fields.get("city"),
                fields.get("language"),
                fields.get("device"),
                fields.get("search_engine"),
                fields["source"],
                fields.get("checked_at"),
            ),
        )
        return row or fields

    async def list_rankings(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_rankings WHERE project_id = %s "
            "ORDER BY checked_at DESC NULLS LAST, created_at DESC NULLS LAST, id DESC",
            (project_id,),
        )

    async def create_alert(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_alerts (project_id, tracked_keyword_id, threshold)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (fields["project_id"], fields.get("tracked_keyword_id"), fields["threshold"]),
        )
        return row or fields

    async def list_alerts(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(self._fetchall, "SELECT * FROM kr_alerts WHERE project_id = %s", (project_id,))

    async def update_alert(self, alert_id: str, **fields: Any) -> dict[str, Any] | None:
        row = await self._run(
            self._fetchone,
            "UPDATE kr_alerts SET last_side = COALESCE(%s, last_side), enabled = COALESCE(%s, enabled) WHERE id = %s RETURNING *",
            (fields.get("last_side"), fields.get("enabled"), alert_id),
        )
        return row

    async def add_alert_event(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_alert_events (
                alert_id, project_id, tracked_keyword_id, previous_position, current_position, threshold, message
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["alert_id"],
                fields["project_id"],
                fields.get("tracked_keyword_id"),
                fields.get("previous_position"),
                fields.get("current_position"),
                fields["threshold"],
                fields["message"],
            ),
        )
        return row or fields

    async def list_alert_events(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_alert_events WHERE project_id = %s ORDER BY created_at DESC",
            (project_id,),
        )

    async def create_list(self, user_id: str, name: str) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            "INSERT INTO kr_keyword_lists (user_id, name) VALUES (%s, %s) RETURNING *",
            (user_id, name),
        )
        return row or {"user_id": user_id, "name": name}

    async def list_lists(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_keyword_lists WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,),
        )

    async def get_list(self, list_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_keyword_lists WHERE id = %s", (list_id,))

    async def rename_list(self, list_id: str, name: str) -> dict[str, Any] | None:
        return await self._run(
            self._fetchone,
            "UPDATE kr_keyword_lists SET name = %s, updated_at = NOW() WHERE id = %s RETURNING *",
            (name, list_id),
        )

    async def add_list_item(self, list_id: str, keyword_id: str) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_keyword_list_items (list_id, keyword_id)
            VALUES (%s, %s)
            ON CONFLICT (list_id, keyword_id) DO UPDATE SET keyword_id = EXCLUDED.keyword_id
            RETURNING *
            """,
            (list_id, keyword_id),
        )
        return row or {"list_id": list_id, "keyword_id": keyword_id}

    async def remove_list_item(self, list_id: str, keyword_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_keyword_list_items WHERE list_id = %s AND keyword_id = %s RETURNING id",
            (list_id, keyword_id),
        )
        return bool(row)

    async def delete_list(self, list_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_keyword_lists WHERE id = %s RETURNING id",
            (list_id,),
        )
        return bool(row)

    async def list_list_items(self, list_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_keyword_list_items WHERE list_id = %s",
            (list_id,),
        )

    async def create_strategy(self, user_id: str, name: str) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            "INSERT INTO kr_strategies (user_id, name) VALUES (%s, %s) RETURNING *",
            (user_id, name),
        )
        return row or {"user_id": user_id, "name": name}

    async def list_strategies(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_strategies WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,),
        )

    async def get_strategy(self, strategy_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_strategies WHERE id = %s", (strategy_id,))

    async def add_strategy_cluster(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_strategy_clusters (strategy_id, name, pillar_keyword_id, suggested_pillar_page)
            VALUES (%s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["strategy_id"],
                fields["name"],
                fields.get("pillar_keyword_id"),
                fields.get("suggested_pillar_page"),
            ),
        )
        return row or fields

    async def list_strategy_clusters(self, strategy_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_strategy_clusters WHERE strategy_id = %s",
            (strategy_id,),
        )

    async def add_strategy_item(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_strategy_items (cluster_id, keyword_id, role, suggested_page)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (cluster_id, keyword_id) DO UPDATE SET role = EXCLUDED.role
            RETURNING *
            """,
            (
                fields["cluster_id"],
                fields["keyword_id"],
                fields.get("role") or "supporting",
                fields.get("suggested_page"),
            ),
        )
        return row or fields

    async def move_strategy_item(self, keyword_id: str, from_cluster: str, to_cluster: str) -> dict[str, Any] | None:
        return await self._run(
            self._fetchone,
            """
            UPDATE kr_strategy_items
            SET cluster_id = %s
            WHERE keyword_id = %s AND cluster_id = %s
            RETURNING *
            """,
            (to_cluster, keyword_id, from_cluster),
        )

    async def list_strategy_items(self, cluster_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_strategy_items WHERE cluster_id = %s",
            (cluster_id,),
        )

    async def remove_strategy_item(self, cluster_id: str, keyword_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_strategy_items WHERE cluster_id = %s AND keyword_id = %s RETURNING id",
            (cluster_id, keyword_id),
        )
        return bool(row)

    async def delete_strategy(self, strategy_id: str) -> bool:
        row = await self._run(
            self._fetchone,
            "DELETE FROM kr_strategies WHERE id = %s RETURNING id",
            (strategy_id,),
        )
        return bool(row)

    async def add_metric_history(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_metric_history (
                keyword_id, metric_name, metric_value, metric_status, market, device, source
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["keyword_id"],
                fields["metric_name"],
                fields.get("metric_value"),
                fields.get("metric_status") or "unavailable",
                fields.get("market") or "default",
                fields.get("device"),
                fields["source"],
            ),
        )
        return row or fields

    async def list_metric_history(self, keyword_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_metric_history WHERE keyword_id = %s ORDER BY observed_at DESC",
            (keyword_id,),
        )

    async def save_personal_kd(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_personal_kd (
                user_id, domain, keyword, normalized_keyword, general_kd, personal_kd,
                factors, missing_signals, recommendation, method
            ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
            RETURNING *
            """,
            (
                fields.get("user_id"),
                fields["domain"],
                fields["keyword"],
                fields["normalized_keyword"],
                fields.get("general_kd"),
                fields.get("personal_kd"),
                json.dumps(fields.get("factors") or {}),
                json.dumps(fields.get("missing_signals") or []),
                fields.get("recommendation"),
                fields["method"],
            ),
        )
        return row or fields

    async def list_personal_kd(
        self, user_id: str | None, domain: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        clauses = ["user_id = %s"]
        params: list[Any] = [user_id]
        if domain:
            clauses.append("domain = %s")
            params.append(domain)
        params.append(limit)
        return await self._run(
            self._fetchall,
            f"SELECT * FROM kr_personal_kd WHERE {' AND '.join(clauses)} ORDER BY calculated_at DESC LIMIT %s",
            tuple(params),
        )

    async def upsert_cannibal_case(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_cannibal_cases (
                user_id, domain, keyword, normalized_keyword, similarity, severity, evidence
            ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (user_id, domain, normalized_keyword) DO UPDATE SET
                similarity = EXCLUDED.similarity,
                severity = EXCLUDED.severity,
                evidence = EXCLUDED.evidence,
                last_detected_at = NOW()
            RETURNING *
            """,
            (
                fields.get("user_id"),
                fields["domain"],
                fields["keyword"],
                fields["normalized_keyword"],
                fields.get("similarity"),
                fields["severity"],
                json.dumps(fields.get("evidence") or {}),
            ),
        )
        return row or fields

    async def replace_cannibal_urls(self, case_id: str, urls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        wanted = {url["url"] for url in urls}
        existing = await self._run(
            self._fetchall,
            "SELECT url FROM kr_cannibal_urls WHERE case_id = %s",
            (case_id,),
        )
        for row in existing:
            if row["url"] not in wanted:
                await self._run(
                    self._execute,
                    "DELETE FROM kr_cannibal_urls WHERE case_id = %s AND url = %s",
                    (case_id, row["url"]),
                )
        stored = []
        for url in urls:
            row = await self._run(
                self._fetchone,
                """
                INSERT INTO kr_cannibal_urls (
                    case_id, url, title, ranking_position, ranking_status
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (case_id, url) DO UPDATE SET
                    title = EXCLUDED.title,
                    ranking_position = EXCLUDED.ranking_position,
                    ranking_status = EXCLUDED.ranking_status,
                    last_detected_at = NOW()
                RETURNING *
                """,
                (
                    case_id,
                    url["url"],
                    url.get("title"),
                    url.get("ranking_position"),
                    url.get("ranking_status") or "unavailable",
                ),
            )
            stored.append(row or url)
        return stored

    async def add_cannibal_history(self, case_id: str, snapshot: dict[str, Any]) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            "INSERT INTO kr_cannibal_history (case_id, snapshot) VALUES (%s, %s::jsonb) RETURNING *",
            (case_id, json.dumps(snapshot)),
        )
        return row or {"case_id": case_id, "snapshot": snapshot}

    async def list_cannibal_cases(self, domain: str | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if user_id:
            clauses.append("user_id = %s")
            params.append(user_id)
        if domain:
            clauses.append("domain = %s")
            params.append(domain)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return await self._run(
            self._fetchall,
            f"SELECT * FROM kr_cannibal_cases {where} ORDER BY last_detected_at DESC",
            tuple(params),
        )

    async def get_cannibal_case(self, case_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_cannibal_cases WHERE id = %s", (case_id,))

    async def update_cannibal_case(self, case_id: str, **fields: Any) -> dict[str, Any] | None:
        return await self._run(
            self._fetchone,
            """
            UPDATE kr_cannibal_cases
            SET review_status = COALESCE(%s, review_status),
                notes = COALESCE(%s, notes)
            WHERE id = %s
            RETURNING *
            """,
            (fields.get("review_status"), fields.get("notes"), case_id),
        )

    async def list_cannibal_urls(self, case_id: str) -> list[dict[str, Any]]:
        return await self._run(self._fetchall, "SELECT * FROM kr_cannibal_urls WHERE case_id = %s", (case_id,))

    async def list_cannibal_history(self, case_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_cannibal_history WHERE case_id = %s ORDER BY detected_at DESC",
            (case_id,),
        )

    async def list_cannibal_details(self, case_ids: list[str]) -> dict[str, dict[str, list[dict[str, Any]]]]:
        ids = [str(case_id) for case_id in case_ids if case_id]
        empty = {case_id: {"competing_urls": [], "history": []} for case_id in ids}
        if not ids:
            return empty

        def _load() -> dict[str, dict[str, list[dict[str, Any]]]]:
            details = {case_id: {"competing_urls": [], "history": []} for case_id in ids}
            with module_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM kr_cannibal_urls WHERE case_id = ANY(%s::uuid[])",
                        (ids,),
                    )
                    for row in cur.fetchall():
                        serialized = _serialize(row)
                        details.setdefault(str(serialized["case_id"]), {"competing_urls": [], "history": []})
                        details[str(serialized["case_id"])]["competing_urls"].append(serialized)
                    cur.execute(
                        """
                        SELECT * FROM kr_cannibal_history
                        WHERE case_id = ANY(%s::uuid[])
                        ORDER BY detected_at DESC
                        """,
                        (ids,),
                    )
                    for row in cur.fetchall():
                        serialized = _serialize(row)
                        details.setdefault(str(serialized["case_id"]), {"competing_urls": [], "history": []})
                        details[str(serialized["case_id"])]["history"].append(serialized)
            return details

        return await self._run(_load)

    async def create_map_project(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_map_projects (
                user_id, business_name, domain, keyword, location_label,
                latitude, longitude, radius_km, grid_size, keywords
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING *
            """,
            (
                fields["user_id"],
                fields.get("business_name"),
                fields.get("domain"),
                fields["keyword"],
                fields.get("location_label"),
                fields["latitude"],
                fields["longitude"],
                fields["radius_km"],
                fields["grid_size"],
                json.dumps(fields.get("keywords") or [fields["keyword"]]),
            ),
        )
        return row or fields

    async def get_map_project(self, project_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_map_projects WHERE id = %s", (project_id,))

    async def list_map_projects(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_map_projects WHERE user_id = %s ORDER BY created_at DESC",
            (user_id,),
        )

    async def add_map_point(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_map_grid_points (project_id, row_index, col_index, latitude, longitude)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["project_id"],
                fields["row_index"],
                fields["col_index"],
                fields["latitude"],
                fields["longitude"],
            ),
        )
        return row or fields

    async def list_map_points(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_map_grid_points WHERE project_id = %s ORDER BY row_index, col_index",
            (project_id,),
        )

    async def add_map_result(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_map_results (
                project_id, grid_point_id, keyword, position, position_status, source, tracked_at
            ) VALUES (%s, %s, %s, %s, %s, %s, COALESCE(%s, NOW()))
            RETURNING *
            """,
            (
                fields["project_id"],
                fields["grid_point_id"],
                fields["keyword"],
                fields.get("position"),
                fields.get("position_status") or "unavailable",
                fields["source"],
                fields.get("tracked_at"),
            ),
        )
        return row or fields

    async def list_map_results(self, project_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_map_results WHERE project_id = %s ORDER BY tracked_at DESC",
            (project_id,),
        )

    async def upsert_gsc_property(self, user_id: str, property_url: str, status: str) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_gsc_properties (user_id, property_url, connection_status)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id, property_url) DO UPDATE SET connection_status = EXCLUDED.connection_status
            RETURNING *
            """,
            (user_id, property_url, status),
        )
        return row or {"user_id": user_id, "property_url": property_url, "connection_status": status}

    async def save_gsc_totals(self, property_id: str, totals: dict[str, Any] | None) -> dict[str, Any] | None:
        if not totals:
            return await self._run(self._fetchone, "SELECT * FROM kr_gsc_properties WHERE id = %s", (property_id,))
        return await self._run(
            self._fetchone,
            """
            UPDATE kr_gsc_properties
            SET last_total_clicks = %s, last_total_impressions = %s
            WHERE id = %s
            RETURNING *
            """,
            (totals.get("clicks"), totals.get("impressions"), property_id),
        )

    async def list_gsc_properties(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(self._fetchall, "SELECT * FROM kr_gsc_properties WHERE user_id = %s", (user_id,))

    async def add_gsc_row(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_gsc_performance (
                property_id, observed_date, query, page, country, device, search_appearance,
                clicks, impressions, ctr, position, query_visibility, source
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["property_id"],
                fields["observed_date"],
                fields.get("query"),
                fields.get("page"),
                fields.get("country"),
                fields.get("device"),
                fields.get("search_appearance"),
                fields.get("clicks"),
                fields.get("impressions"),
                fields.get("ctr"),
                fields.get("position"),
                fields.get("query_visibility") or "visible",
                fields.get("source") or "google_search_console",
            ),
        )
        return row or fields

    async def list_gsc_rows(self, property_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_gsc_performance WHERE property_id = %s ORDER BY observed_date DESC",
            (property_id,),
        )

    async def replace_gsc_rows(self, property_id: str, source: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        await self._run(
            self._execute,
            "DELETE FROM kr_gsc_performance WHERE property_id = %s AND source = %s",
            (property_id, source),
        )
        stored = []
        for row in rows:
            stored.append(await self.add_gsc_row(property_id=property_id, source=source, **row))
        return stored

    async def list_gsc_query_rows(self) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            """
            SELECT * FROM kr_gsc_performance
            WHERE query IS NOT NULL AND query <> '' AND page IS NULL
            ORDER BY observed_date DESC
            """,
        )

    async def create_analytics_site(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            "INSERT INTO kr_analytics_sites (user_id, name, domain) VALUES (%s, %s, %s) RETURNING *",
            (fields["user_id"], fields["name"], fields["domain"]),
        )
        return row or fields

    async def list_analytics_sites(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(self._fetchall, "SELECT * FROM kr_analytics_sites WHERE user_id = %s", (user_id,))

    async def get_analytics_site(self, site_id: str) -> dict[str, Any] | None:
        return await self._run(self._fetchone, "SELECT * FROM kr_analytics_sites WHERE id = %s", (site_id,))

    async def add_analytics_event(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_analytics_events (
                site_id, event_name, visitor_id, session_id, page_url, referrer, source,
                device, browser, country, is_exit, is_conversion, payload
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING *
            """,
            (
                fields["site_id"],
                fields["event_name"],
                fields.get("visitor_id"),
                fields.get("session_id"),
                fields.get("page_url"),
                fields.get("referrer"),
                fields.get("source"),
                fields.get("device"),
                fields.get("browser"),
                fields.get("country"),
                bool(fields.get("is_exit")),
                bool(fields.get("is_conversion")),
                json.dumps(fields.get("payload") or {}),
            ),
        )
        return row or fields

    async def list_analytics_events(self, site_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_analytics_events WHERE site_id = %s ORDER BY occurred_at DESC",
            (site_id,),
        )

    async def create_funnel(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            "INSERT INTO kr_analytics_funnels (site_id, name, steps) VALUES (%s, %s, %s::jsonb) RETURNING *",
            (fields["site_id"], fields["name"], json.dumps(fields.get("steps") or [])),
        )
        return row or fields

    async def list_funnels(self, site_id: str) -> list[dict[str, Any]]:
        return await self._run(self._fetchall, "SELECT * FROM kr_analytics_funnels WHERE site_id = %s", (site_id,))

    async def add_ga_row(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_ga_rows (
                site_id, observed_date, metric_name, dimension, dimension_value, metric_value, source
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                fields["site_id"],
                fields.get("observed_date"),
                fields["metric_name"],
                fields.get("dimension"),
                fields.get("dimension_value"),
                fields.get("metric_value"),
                fields["source"],
            ),
        )
        return row or fields

    async def list_ga_rows(self, site_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_ga_rows WHERE site_id = %s ORDER BY created_at DESC",
            (site_id,),
        )

    async def replace_ga_rows(self, site_id: str, source: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        await self._run(
            self._execute,
            "DELETE FROM kr_ga_rows WHERE site_id = %s AND source = %s",
            (site_id, source),
        )
        stored = []
        for row in rows:
            stored.append(await self.add_ga_row(site_id=site_id, source=source, **row))
        return stored

    async def add_ai_mention(self, **fields: Any) -> dict[str, Any]:
        row = await self._run(
            self._fetchone,
            """
            INSERT INTO kr_ai_mentions (
                project_id, user_id, platform, prompt, mention_type, brand, cited_url, competitor, citation, source, tracked_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, COALESCE(%s, NOW()))
            RETURNING *
            """,
            (
                fields.get("project_id"),
                fields.get("user_id"),
                fields["platform"],
                fields["prompt"],
                fields["mention_type"],
                fields.get("brand"),
                fields.get("cited_url"),
                fields.get("competitor"),
                json.dumps(fields.get("citation") or {}),
                fields["source"],
                fields.get("tracked_at"),
            ),
        )
        return row or fields

    async def list_ai_mentions(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(
            self._fetchall,
            "SELECT * FROM kr_ai_mentions WHERE user_id = %s ORDER BY tracked_at DESC",
            (user_id,),
        )


_repository: MemoryModuleRepository | PostgresModuleRepository | None = None


def get_module_repository() -> MemoryModuleRepository | PostgresModuleRepository:
    global _repository
    if _repository is None:
        _repository = MemoryModuleRepository() if memory_store_enabled() else PostgresModuleRepository()
    return _repository


def reset_module_repository() -> MemoryModuleRepository:
    global _repository
    _repository = MemoryModuleRepository()
    return _repository
