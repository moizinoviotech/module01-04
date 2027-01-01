"""Module 01 application services."""
from __future__ import annotations

import asyncio
import csv
import io
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from modules.module_01_keyword_research.cannibalization.analysis import (
    canonical_ranking_url,
    canonical_report_domain,
    detect_cannibalization,
)
from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
from modules.module_01_keyword_research.shared_services.gemini import GeminiApiError, check_ai_answer
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError, get_module_repository
from modules.module_01_keyword_research.shared_services.geo import generate_grid
from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    dataforseo_configured,
    dataforseo_keyword_difficulty_lookup,
)
from modules.module_01_keyword_research.shared_services.integrations import (
    ai_source_available,
    gsc_source_available,
    integration_status,
    maps_source_available,
    ranking_source_available,
    volume_source_available,
)
from modules.module_01_keyword_research.shared_services.metrics import (
    alert_side,
    ctr,
    hidden_query_gap,
    ranking_distribution,
    share_of_voice,
    top_ten_coverage,
    weighted_average_position,
    weighted_visibility,
)
from modules.module_01_keyword_research.shared_services.crawler_adapter import get_crawler_adapter
from modules.module_01_keyword_research.shared_services.live_serp import live_google_maps, live_google_organic
from modules.module_01_keyword_research.shared_services.serpapi import (
    find_all_domain_rankings,
    find_domain_ranking,
    find_maps_ranking,
    location_for,
    resolve_search_location,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_clustering import cluster_keywords
from modules.module_01_keyword_research.keywords_explorer.metric_filters import matches_metric_filters
from modules.module_01_keyword_research.keywords_explorer.parent_topic import generate_parent_topic
from modules.module_01_keyword_research.keywords_explorer.related_keywords import find_related_keywords
from modules.module_01_keyword_research.keywords_explorer.search_intent import classify_intent
from modules.module_01_keyword_research.keywords_explorer.serp_analysis import serp_analysis
from modules.module_01_keyword_research.keywords_explorer.repository import get_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.service import (
    _public_keyword,
    get_keywords_explorer_service,
)
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import (
    auto_crawl_enabled,
    crawl_seed_urls,
    find_keyword_urls,
    harvest_links_from_stored_pages,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_difficulty import calculate_difficulty
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    content_tokens,
    distinctive_seed_tokens,
    distinctive_token_overlap,
    domain_matches,
    expand_seed_tokens,
    normalize_domain,
    normalize_keyword,
    phrase_matches,
    seed_keyword_matches,
    seed_token_overlap,
    seed_tokens_match,
    tokenize,
    url_hostname,
    url_matches_domain,
)
from shared.crawler.url_normalizer import normalize_url


class Module01Error(ValueError):
    """Raised for invalid Module 01 input."""


FORBIDDEN_IMPORT_SOURCES = {"", "google", "invented", "fake", "demo", "sample"}


def require_import_source(source: str | None) -> str:
    label = (source or "").strip()
    if label.lower() in FORBIDDEN_IMPORT_SOURCES:
        raise Module01Error("Imported observations require an explicit non-fabricated source label")
    return label


def _in_range(value: str | None, start: str | None, end: str | None) -> bool:
    if not value:
        return True
    day = str(value)[:10]
    if start and day < start:
        return False
    if end and day > end:
        return False
    return True


def _merge_keywords(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for group in groups:
        for item in group:
            key = str(item.get("id") or item.get("normalized_keyword") or "")
            if key and key not in merged:
                merged[key] = item
    return list(merged.values())


def _latest_positions(rankings: list[dict[str, Any]], domain: str) -> dict[str, dict[str, Any]]:
    """Prefer the newest real observation over disconnected-source placeholders."""
    latest: dict[str, dict[str, Any]] = {}
    placeholders: dict[str, dict[str, Any]] = {}
    for row in rankings:
        if row.get("domain") != domain:
            continue
        key = str(row.get("tracked_keyword_id"))
        if row.get("source") == "ranking_source_unavailable":
            placeholders.setdefault(key, row)
            continue
        if key not in latest:
            latest[key] = row
    for key, row in placeholders.items():
        latest.setdefault(key, row)
    return latest


def _parse_alert_sides(raw: Any) -> dict[str, str]:
    if not raw:
        return {}
    if raw in {"better_or_equal", "worse"}:
        return {"__legacy__": str(raw)}
    if isinstance(raw, dict):
        return {str(key): str(value) for key, value in raw.items()}
    try:
        parsed = json.loads(str(raw))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {"__legacy__": str(raw)}
    if isinstance(parsed, dict):
        return {str(key): str(value) for key, value in parsed.items()}
    return {}


def _ranking_position(row: dict[str, Any] | None) -> int | None:
    if not row or row.get("position_status") == "unavailable":
        return None
    position = row.get("position")
    if position is None:
        return None
    try:
        value = int(position)
    except (TypeError, ValueError):
        return None
    return value if value >= 1 else None


async def _public_keywords_by_id(keyword_ids: list[str]) -> dict[str, dict[str, Any]]:
    repo = get_keyword_repository()
    ids = [str(keyword_id) for keyword_id in keyword_ids if keyword_id]
    if hasattr(repo, "hydrate_keywords"):
        hydrated = await repo.hydrate_keywords(ids)
        public = {}
        for row in hydrated:
            item = _public_keyword(row)
            item["source_pages"] = item.get("sources") or []
            public[str(row.get("id"))] = item
        return public
    explorer = get_keywords_explorer_service()
    public = {}
    for keyword_id in ids:
        item = await explorer.get_keyword(keyword_id)
        if item:
            public[keyword_id] = item
    return public


class KeywordResearchService:
    """Coordinate shared Module 01 workflows."""

    def __init__(self) -> None:
        self._ready = False

    @property
    def repo(self):
        return get_module_repository()

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        if not await self.repo.tables_ready():
            raise ModuleRepositoryError(
                "Module 01 tables are missing. Apply database/features/keyword_research.sql."
            )
        self._ready = True

    async def overview(self, keyword_id: str) -> dict[str, Any] | None:
        detail = await get_keywords_explorer_service().get_keyword(keyword_id)
        if not detail:
            return None
        related, history, serp = await asyncio.gather(
            get_keywords_explorer_service().related(keyword_id),
            self.repo.list_metric_history(keyword_id),
            serp_analysis(
                keyword=detail.get("keyword"),
                market=detail.get("market") if detail.get("market") not in {None, "", "default"} else "US",
                language=detail.get("language") or "en",
            ),
        )
        serp_status = serp.get("serp_status") or "unavailable"
        volume_connected = detail.get("search_volume") is not None or detail.get("cpc") is not None
        return {
            **detail,
            "clicks": detail.get("clicks") if detail.get("clicks") is not None else await self._gsc_clicks_for_keyword(detail.get("keyword")),
            "traffic_potential": detail.get("traffic_potential"),
            "competition": None,
            "serp": {
                "status": serp_status,
                "results": serp.get("results") or [],
                "features": serp.get("features") or [],
                "related_questions": serp.get("related_questions") or [],
                "related_searches": serp.get("related_searches") or [],
                "disclaimer": serp.get("disclaimer") or serp.get("message"),
                "message": serp.get("message"),
            },
            "search_volume_trend": history,
            "related": (related or {}).get("related") or [],
            "disclaimer": (
                "Volume and CPC come from DataForSEO or Keyword Planner when a measured source is connected. "
                if volume_connected
                else (
                    "Volume and CPC stay empty until DataForSEO or Keyword Planner is connected. "
                    if not volume_source_available()
                    else "Volume and CPC stay empty until a measured lookup returns values. "
                )
            )
            + "Clicks come from Search Console query rows when they exist. "
            + (
                "SERP rows come from live Google results."
                if serp_status == "available"
                else "SERP rows stay empty until a ranking source is connected."
            ),
        }

    async def magic_tool(
        self,
        *,
        query: str | None = None,
        intent: str | None = None,
        min_difficulty: float | None = None,
        max_difficulty: float | None = None,
        market: str = "default",
        language: str = "en",
        mode: str = "matching",
        sort: str = "keyword",
        limit: int = 50,
        offset: int = 0,
        min_volume: float | None = None,
        max_volume: float | None = None,
        min_cpc: float | None = None,
        max_cpc: float | None = None,
        treat_null_as_zero: bool = False,
        device: str | None = None,
    ) -> dict[str, Any]:
        metric_filters = {
            "min_difficulty": min_difficulty,
            "max_difficulty": max_difficulty,
            "min_volume": min_volume,
            "max_volume": max_volume,
            "min_cpc": min_cpc,
            "max_cpc": max_cpc,
            "treat_null_as_zero": treat_null_as_zero,
        }
        explorer = get_keywords_explorer_service()
        try:
            from modules.module_01_keyword_research.keywords_explorer.service import validate_metric_ranges

            validate_metric_ranges(
                min_difficulty=min_difficulty,
                max_difficulty=max_difficulty,
                min_volume=min_volume,
                max_volume=max_volume,
                min_cpc=min_cpc,
                max_cpc=max_cpc,
            )
        except ValueError as exc:
            raise Module01Error(str(exc)) from exc
        if query and not normalize_keyword(query):
            raise Module01Error("Invalid keyword")
        seed = normalize_keyword(query) if query else ""
        crawler_meta: dict[str, Any] = {}
        crawler_corpus: list[dict[str, Any]] = []
        dataforseo_meta: dict[str, Any] = {}
        if seed and mode != "people_also_talk":
            if dataforseo_configured():
                try:
                    dataforseo_meta = await explorer.import_dataforseo_keyword_ideas(
                        seed,
                        market=market,
                        language=language,
                        limit=max(limit, 50),
                    )
                except Exception as exc:
                    dataforseo_meta = {
                        "status": "unavailable",
                        "provider": "dataforseo",
                        "items": [],
                        "message": str(exc),
                    }
            crawler_meta = await explorer.crawler_keywords_for_seed(
                seed,
                market=market,
                language=language,
                limit=max(limit, 50),
                include_extracted=mode in {"questions", "long_tail", "related", "also_rank"},
                allow_crawl=False,
            )
            crawler_corpus = [
                item
                for item in (crawler_meta.get("corpus") or [])
                if matches_metric_filters(item, metric_filters)
                and (not intent or item.get("intent") == intent)
            ]
        if mode == "people_also_talk":
            items = await self._people_also_talk_items(
                query=query or seed,
                market=market,
                language=language,
                device=device,
                intent=intent,
                metric_filters=metric_filters,
            )
            listed = {"items": items, "total": len(items)}
        else:
            use_query_filter = not (seed and mode in {"questions", "long_tail", "related", "also_rank"})
            listed = await explorer.list_keywords(
                q=query if use_query_filter else None,
                intent=intent,
                market=market,
                language=language,
                device=device,
                limit=10000,
                offset=0,
                **metric_filters,
            )
            items = [item for item in listed["items"] if matches_metric_filters(item, metric_filters)]
            dataforseo_items = [
                item
                for item in (dataforseo_meta.get("items") or [])
                if matches_metric_filters(item, metric_filters)
                and (not intent or item.get("intent") == intent)
            ]
            items = _merge_keywords(
                items,
                dataforseo_items,
                crawler_corpus if mode != "matching" else [],
            )
        seed_tokens = set(expand_seed_tokens(seed) or content_tokens(seed) or tokenize(seed))
        distinctive = set(distinctive_seed_tokens(seed) or seed_tokens)
        crawler_keys = {
            str(item.get("id") or item.get("normalized_keyword") or "")
            for item in crawler_corpus
        }

        def _keyword_text(item: dict[str, Any]) -> str:
            return str(item.get("normalized_keyword") or item.get("keyword") or "")

        def _related_to_seed(item: dict[str, Any]) -> bool:
            keyword = _keyword_text(item)
            if not seed:
                return True
            if seed_keyword_matches(seed, keyword) or seed_tokens_match(seed, keyword) or phrase_matches(seed, keyword):
                return True
            needed = distinctive_seed_tokens(seed) or list(distinctive)
            overlap = distinctive_token_overlap(seed, set(tokenize(keyword)))
            min_overlap = 1 if len(needed) <= 1 else min(2, len(needed))
            return overlap >= min_overlap

        def _from_matched_pages(item: dict[str, Any]) -> bool:
            return str(item.get("id") or item.get("normalized_keyword") or "") in crawler_keys

        crawler_available = bool(crawler_meta.get("crawler_data_available")) if seed else True
        if seed and not crawler_available and mode not in {"matching", "people_also_talk"}:
            items = []
        elif mode == "matching":
            crawler_matching = [
                item
                for item in crawler_corpus
                if not seed
                or seed_keyword_matches(seed, _keyword_text(item))
                or seed_tokens_match(seed, _keyword_text(item))
                or phrase_matches(seed, _keyword_text(item))
            ]
            items = [
                item
                for item in _merge_keywords(items, crawler_matching)
                if not seed
                or seed_keyword_matches(seed, _keyword_text(item))
                or seed_tokens_match(seed, _keyword_text(item))
                or phrase_matches(seed, _keyword_text(item))
            ]
        elif mode == "questions":
            items = [
                item
                for item in items
                if (item.get("normalized_keyword") or "").split(" ")[0]
                in {"how", "what", "why", "when", "where", "who"}
                and len((item.get("normalized_keyword") or "").split()) >= 3
                and (_related_to_seed(item) or _from_matched_pages(item))
            ]
        elif mode == "long_tail":
            items = [
                item
                for item in items
                if len((item.get("normalized_keyword") or "").split()) >= 3
                and _related_to_seed(item)
            ]
        elif mode == "related" and seed:
            related_pool = [
                item
                for item in items
                if seed != item.get("normalized_keyword")
                and (_from_matched_pages(item) or _related_to_seed(item))
            ]
            related = find_related_keywords(
                {"normalized_keyword": seed, "keyword": seed},
                related_pool,
                limit=max(limit + offset, 50),
                min_score=10.0,
            )
            related_ids = {str(item.get("id")) for item in related if item.get("id")}
            related_names = {item.get("normalized_keyword") for item in related}
            items = [
                item
                for item in related_pool
                if (
                    str(item.get("id")) in related_ids
                    or item.get("normalized_keyword") in related_names
                    or _related_to_seed(item)
                )
            ]
        elif mode == "also_rank" and seed:
            items = [
                item
                for item in (crawler_corpus or items)
                if seed != _keyword_text(item) and _from_matched_pages(item)
            ]
        elif mode == "people_also_talk":
            items = [
                item
                for item in items
                if matches_metric_filters(item, metric_filters)
                and (not intent or item.get("intent") == intent)
            ]
        reverse = sort.startswith("-")
        key = sort[1:] if reverse else sort
        numeric_sort_fields = {
            "search_volume",
            "cpc",
            "difficulty",
            "clicks",
            "traffic_potential",
            "relevance_score",
            "relevance",
        }
        if key == "relevance":
            key = "relevance_score"
        present = [item for item in items if item.get(key) is not None]
        missing = [item for item in items if item.get(key) is None]
        if key in numeric_sort_fields:
            def _numeric_key(item: dict[str, Any]) -> float:
                try:
                    return float(item.get(key))
                except (TypeError, ValueError):
                    return 0.0

            present.sort(key=_numeric_key, reverse=reverse)
        else:
            present.sort(key=lambda item: str(item.get(key) or "").lower(), reverse=reverse)
        items = present + missing
        total = len(items)
        page = items[offset : offset + limit]
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in page:
            token = (item.get("normalized_keyword") or "other").split(" ")[0]
            groups[token].append(item)
        payload = {
            "items": page,
            "total": total,
            "limit": limit,
            "offset": offset,
            "groups": groups,
            "filters": {
                "search_volume": "applied",
                "cpc": "applied",
                "difficulty": "applied",
                "intent": intent,
                "market": market,
                "language": language,
                "device": device,
                "device_metrics": "unavailable",
                "treat_null_as_zero": treat_null_as_zero,
            },
            "disclaimer": (
                "Volume, CPC, and Keyword Difficulty filters use stored measured values from "
                "DataForSEO or Keyword Planner. NULL volume, CPC, or KD is excluded unless "
                "treat_null_as_zero is selected. Device-specific demand metrics stay unavailable "
                "without a measurement source."
            ),
            "requested_filters": {
                "min_volume": min_volume,
                "max_volume": max_volume,
                "min_cpc": min_cpc,
                "max_cpc": max_cpc,
                "min_difficulty": min_difficulty,
                "max_difficulty": max_difficulty,
                "intent": intent,
                "market": market,
                "device": device,
                "treat_null_as_zero": treat_null_as_zero,
                "applied": True,
            },
        }
        if seed:
            payload["seed"] = seed
            payload["seed_keyword"] = crawler_meta.get("seed_keyword")
            payload["pages_indexed"] = crawler_meta.get("pages_indexed")
            payload["pages_matched"] = crawler_meta.get("pages_matched") or crawler_meta.get("pages_examined") or 0
            payload["crawler_data_available"] = bool(crawler_meta.get("crawler_data_available"))
            if dataforseo_configured() and dataforseo_meta.get("status") == "ok":
                payload["volume_provider"] = "dataforseo"
                if dataforseo_meta.get("message") and not dataforseo_meta.get("cached"):
                    payload["message"] = dataforseo_meta.get("message")
                if dataforseo_meta.get("disclaimer"):
                    payload["disclaimer"] = dataforseo_meta.get("disclaimer")
            elif crawler_meta.get("message") and not items:
                payload["message"] = crawler_meta["message"]
            elif crawler_meta.get("disclaimer"):
                payload["disclaimer"] = (
                    "Matching terms, questions, also rank for, and related keywords use indexed crawler content. "
                    + str(crawler_meta.get("disclaimer"))
                )
            if mode == "also_rank" and not items:
                payload["message"] = (
                    crawler_meta.get("message")
                    or "Also rank for lists other keywords found on indexed pages that mention this seed. "
                    "No matching crawler pages yet."
                )
        if mode == "people_also_talk" and not items:
            payload["message"] = (
                "People also talk about uses Google People Also Ask. "
                "This list stays empty when SERP is disconnected or Google returns no questions."
            )
            payload["disclaimer"] = payload["message"]
        return payload

    async def _people_also_talk_items(
        self,
        *,
        query: str,
        market: str,
        language: str,
        device: str | None,
        intent: str | None,
        metric_filters: dict[str, Any],
    ) -> list[dict[str, Any]]:
        serp = await serp_analysis(
            keyword=query,
            market=market,
            language=language,
            device=device,
        )
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in serp.get("related_questions") or []:
            phrase = str(row.get("question") or "").strip()
            normalized = normalize_keyword(phrase)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            intent_info = classify_intent(phrase)
            item = {
                "keyword": phrase,
                "normalized_keyword": normalized,
                "search_volume": None,
                "cpc": None,
                "clicks": None,
                "traffic_potential": None,
                "difficulty": None,
                "intent": intent_info.get("intent"),
                "source": "people_also_ask",
                "serp_status": serp.get("serp_status") or "unavailable",
            }
            if not matches_metric_filters(item, metric_filters):
                continue
            if intent and item.get("intent") != intent:
                continue
            items.append(item)
        return items

    async def create_rank_project(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        await self.ensure_ready()
        domain = normalize_domain(payload.get("domain"))
        if not domain:
            raise Module01Error("Invalid domain")
        device = payload.get("device") or "desktop"
        if device not in {"desktop", "mobile"}:
            raise Module01Error("device must be desktop or mobile")
        return await self.repo.create_rank_project(
            user_id=user_id,
            name=payload.get("name") or domain,
            domain=domain,
            country=payload.get("country") or "US",
            city=payload.get("city"),
            language=payload.get("language") or "en",
            search_engine=payload.get("search_engine") or "google",
            device=device,
        )

    async def update_rank_project(self, project_id: str, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        device = payload.get("device") or project.get("device") or "desktop"
        if device not in {"desktop", "mobile"}:
            raise Module01Error("device must be desktop or mobile")
        updated = await self.repo.update_rank_project(
            project_id,
            name=payload.get("name") or project.get("name"),
            country=payload.get("country") or project.get("country") or "US",
            city=payload.get("city") if "city" in payload else project.get("city"),
            language=payload.get("language") or project.get("language") or "en",
            search_engine=payload.get("search_engine") or project.get("search_engine") or "google",
            device=device,
        )
        if not updated:
            raise Module01Error("Project not found")
        return updated

    async def delete_rank_project(self, project_id: str, user_id: str) -> dict[str, Any]:
        await self.require_project(project_id, user_id)
        deleted = await self.repo.delete_rank_project(project_id)
        if not deleted:
            raise Module01Error("Project not found")
        return {"deleted": True, "id": project_id}

    async def require_project(self, project_id: str, user_id: str) -> dict[str, Any]:
        project = await self.repo.get_rank_project(project_id)
        if not project:
            raise Module01Error("Project not found")
        if str(project.get("user_id")) != str(user_id):
            raise PermissionError("You do not own this project")
        return project

    async def add_tracked_keyword(self, project_id: str, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        keyword = (payload.get("keyword") or "").strip()
        normalized = normalize_keyword(keyword)
        if not normalized:
            raise Module01Error("Invalid keyword")
        saved = await get_keywords_explorer_service().save_keyword(
            keyword,
            market=project.get("country") or "default",
            language=project.get("language") or "en",
            source="rank_tracker",
        )
        return await self.repo.add_tracked_keyword(
            project_id=project_id,
            keyword_id=saved.get("id"),
            keyword=keyword,
            normalized_keyword=normalized,
            tags=payload.get("tags") or [],
            group_name=payload.get("group_name"),
        )

    async def add_competitor(self, project_id: str, user_id: str, domain: str) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        normalized = normalize_domain(domain)
        if not normalized:
            raise Module01Error("Invalid competitor domain")
        if normalized == project["domain"]:
            raise Module01Error("Competitor domain must be different from the tracked website")
        return await self.repo.add_competitor(project_id, normalized)

    async def add_tracked_keywords(self, project_id: str, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        items = payload.get("keywords") or payload.get("items") or []
        if isinstance(items, str):
            items = [line.strip() for line in items.splitlines() if line.strip()]
        if not isinstance(items, list) or not items:
            raise Module01Error("Provide at least one keyword")
        stored = []
        for item in items:
            if isinstance(item, str):
                row = {"keyword": item, "tags": payload.get("tags") or [], "group_name": payload.get("group_name")}
            elif isinstance(item, dict):
                row = {
                    "keyword": item.get("keyword"),
                    "tags": item.get("tags") if item.get("tags") is not None else payload.get("tags") or [],
                    "group_name": item.get("group_name") if item.get("group_name") is not None else payload.get("group_name"),
                }
            else:
                raise Module01Error("Each keyword must be text or an object with a keyword field")
            stored.append(await self.add_tracked_keyword(project_id, user_id, row))
        return {"items": stored, "count": len(stored)}

    async def delete_tracked_keyword(self, project_id: str, user_id: str, keyword_id: str) -> dict[str, Any]:
        await self.require_project(project_id, user_id)
        deleted = await self.repo.delete_tracked_keyword(project_id, keyword_id)
        if not deleted:
            raise Module01Error("Tracked keyword not found")
        return {"deleted": True, "id": keyword_id}

    async def delete_competitor(self, project_id: str, user_id: str, competitor_id: str) -> dict[str, Any]:
        await self.require_project(project_id, user_id)
        deleted = await self.repo.delete_competitor(project_id, competitor_id)
        if not deleted:
            raise Module01Error("Competitor not found")
        return {"deleted": True, "id": competitor_id}

    async def check_rankings(self, project_id: str, user_id: str) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        keywords = await self.repo.list_tracked_keywords(project_id)
        if not keywords:
            return {
                "status": "empty",
                "message": "Add a tracked keyword first. Rank Tracker does not invent rankings from a domain crawl.",
                "checked": 0,
                "results": [],
            }
        competitors = await self.repo.list_competitors(project_id)
        tracked_domains = []
        for domain in [project["domain"], *[item["domain"] for item in competitors]]:
            if domain and domain not in tracked_domains:
                tracked_domains.append(domain)

        async def store_domain_rank(
            *,
            keyword: dict[str, Any],
            domain: str,
            match: dict[str, Any] | None,
            payload: dict[str, Any] | None,
            source: str,
            missing_status: str,
        ) -> dict[str, Any]:
            return await self.repo.add_ranking(
                project_id=project_id,
                tracked_keyword_id=keyword["id"],
                domain=domain,
                ranking_url=(match or {}).get("url"),
                position=(match or {}).get("position"),
                position_status="ranked" if match else missing_status,
                serp_features=(payload or {}).get("features") or [],
                featured_snippet=(payload or {}).get("featured_snippet"),
                local_pack=(payload or {}).get("local_pack"),
                country=project.get("country"),
                city=project.get("city"),
                language=project.get("language"),
                device=project.get("device"),
                search_engine=project.get("search_engine"),
                source=source,
            )

        location_info = await resolve_search_location(city=project.get("city"), country=project.get("country"))
        if ranking_source_available():
            stored = []
            sources: list[str] = []
            live_ok = 0
            for keyword in keywords:
                payload = await live_google_organic(
                    keyword["keyword"],
                    hl=project.get("language") or "en",
                    gl=project.get("country") or "US",
                    location=location_info.get("location") or location_for(city=project.get("city"), country=project.get("country")),
                    device=project.get("device"),
                    num=100,
                    market=project.get("country") or "US",
                )
                organic = payload.get("organic_results") or []
                provider = str(payload.get("provider") or "ranking_source")
                available = payload.get("status") == "available"
                if available:
                    live_ok += 1
                    sources.append(provider)
                for domain in tracked_domains:
                    stored.append(
                        await store_domain_rank(
                            keyword=keyword,
                            domain=domain,
                            match=find_domain_ranking(organic, domain) if available else None,
                            payload=payload if available else None,
                            source=provider if available else "ranking_source_unavailable",
                            missing_status="not_in_top_results" if available else "unavailable",
                        )
                    )
            if live_ok:
                await self.evaluate_alerts(project_id)
                source_label = ", ".join(dict.fromkeys(sources)) or "live SERP"
                message = (
                    f"Live Google positions were collected from {source_label} "
                    "for the tracked site and competitors."
                )
                if live_ok < len(keywords):
                    message = (
                        f"{message} {len(keywords) - live_ok} keyword(s) stayed unavailable "
                        "and were not invented."
                    )
                if location_info.get("warning"):
                    message = f"{message} {location_info['warning']}"
                return {
                    "status": "ok",
                    "message": message,
                    "checked": len(keywords),
                    "results": stored,
                    "source": sources[0] if sources else "live_serp",
                    "competitors_checked": [item["domain"] for item in competitors],
                    "location": location_info.get("location"),
                    "location_warning": location_info.get("warning"),
                }
            return {
                "status": "unavailable",
                "message": (
                    payload.get("message")
                    if keywords
                    else "No authorized ranking source returned live Google positions. "
                    "Positions were stored as unavailable and are not invented."
                ),
                "checked": len(keywords),
                "results": stored,
            }
        stored = []
        for keyword in keywords:
            for domain in tracked_domains:
                stored.append(
                    await store_domain_rank(
                        keyword=keyword,
                        domain=domain,
                        match=None,
                        payload=None,
                        source="ranking_source_unavailable",
                        missing_status="unavailable",
                    )
                )
        return {
            "status": "unavailable",
            "message": "No authorized ranking source is connected. Positions were stored as unavailable.",
            "checked": len(keywords),
            "results": stored,
        }

    async def import_rankings(self, project_id: str, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        source = require_import_source(source)
        keywords = {item["normalized_keyword"]: item for item in await self.repo.list_tracked_keywords(project_id)}
        staged: list[tuple[dict[str, Any], dict[str, Any], int | None]] = []
        for row in rows:
            if not isinstance(row, dict):
                raise Module01Error("Each ranking row must be an object")
            raw_position = row.get("position")
            position: int | None = None
            if raw_position is not None:
                if isinstance(raw_position, bool) or not isinstance(raw_position, (int, float)):
                    raise Module01Error("Ranking position must be a positive integer or null")
                if float(raw_position) != int(raw_position) or int(raw_position) < 1:
                    raise Module01Error("Ranking position must be a positive integer or null")
                position = int(raw_position)
            normalized = normalize_keyword(row.get("keyword"))
            tracked = keywords.get(normalized)
            if not tracked:
                continue
            staged.append((row, tracked, position))
        stored = []
        for row, tracked, position in staged:
            stored.append(
                await self.repo.add_ranking(
                    project_id=project_id,
                    tracked_keyword_id=tracked["id"],
                    domain=normalize_domain(row.get("domain")) or project["domain"],
                    ranking_url=row.get("ranking_url"),
                    position=position,
                    position_status="ranked" if position is not None else row.get("position_status") or "unavailable",
                    serp_features=row.get("serp_features") or [],
                    featured_snippet=row.get("featured_snippet"),
                    local_pack=row.get("local_pack"),
                    country=project.get("country"),
                    city=project.get("city"),
                    language=project.get("language"),
                    device=row.get("device") or project.get("device"),
                    search_engine=project.get("search_engine"),
                    source=source,
                    checked_at=row.get("checked_at"),
                )
            )
        await self.evaluate_alerts(project_id)
        return {"imported": len(stored), "results": stored}

    async def ranking_reports(self, project_id: str, user_id: str) -> dict[str, Any]:
        project = await self.require_project(project_id, user_id)
        keywords, rankings, competitors = await asyncio.gather(
            self.repo.list_tracked_keywords(project_id),
            self.repo.list_rankings(project_id),
            self.repo.list_competitors(project_id),
        )
        latest = _latest_positions(rankings, project["domain"])
        latest_by_competitor = {
            item["domain"]: _latest_positions(rankings, item["domain"])
            for item in competitors
        }
        positions = []
        current = []
        for keyword in keywords:
            row = latest.get(str(keyword["id"]))
            position = _ranking_position(row)
            positions.append(position)
            competitor_rows = []
            for competitor in competitors:
                competitor_row = latest_by_competitor.get(competitor["domain"], {}).get(str(keyword["id"]))
                competitor_rows.append(
                    {
                        "domain": competitor["domain"],
                        "position": _ranking_position(competitor_row),
                        "position_status": (competitor_row or {}).get("position_status") or "pending",
                        "ranking_url": (competitor_row or {}).get("ranking_url"),
                        "checked_at": (competitor_row or {}).get("checked_at"),
                    }
                )
            current.append(
                {
                    "id": keyword["id"],
                    "keyword": keyword["keyword"],
                    "tags": keyword.get("tags") or [],
                    "group_name": keyword.get("group_name"),
                    "position": position,
                    "position_status": (row or {}).get("position_status") or "pending",
                    "ranking_url": (row or {}).get("ranking_url"),
                    "serp_features": (row or {}).get("serp_features") or [],
                    "featured_snippet": (row or {}).get("featured_snippet"),
                    "local_pack": (row or {}).get("local_pack"),
                    "checked_at": (row or {}).get("checked_at"),
                    "competitors": competitor_rows,
                }
            )
        history = rankings
        changes = []
        by_keyword: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rankings:
            if row.get("domain") == project["domain"]:
                by_keyword[str(row["tracked_keyword_id"])].append(row)
        for keyword in keywords:
            series = [
                row
                for row in (by_keyword.get(str(keyword["id"])) or [])
                if row.get("source") != "ranking_source_unavailable"
            ]
            if len(series) >= 2:
                current_pos = _ranking_position(series[0])
                previous_pos = _ranking_position(series[1])
                delta = None
                if current_pos is not None and previous_pos is not None:
                    delta = previous_pos - current_pos
                changes.append(
                    {
                        "keyword": keyword["keyword"],
                        "previous_position": previous_pos,
                        "current_position": current_pos,
                        "change": delta,
                        "change_status": "available" if delta is not None else "unavailable",
                    }
                )
        change_by_keyword = {row["keyword"]: row for row in changes}
        for item in current:
            change = change_by_keyword.get(item["keyword"]) or {}
            item["previous_position"] = change.get("previous_position")
            item["change"] = change.get("change")
            item["change_status"] = change.get("change_status") or "unavailable"
        competitor_report = []
        domains = [project["domain"], *[item["domain"] for item in competitors]]
        domain_positions: dict[str, list[int | None]] = {}
        for domain in domains:
            latest_domain = _latest_positions(rankings, domain)
            domain_positions[domain] = [
                _ranking_position(latest_domain.get(str(keyword["id"])))
                for keyword in keywords
            ]
            competitor_report.append(
                {
                    "domain": domain,
                    **top_ten_coverage(domain_positions[domain]),
                    **weighted_visibility(domain_positions[domain]),
                }
            )
        tagged = defaultdict(list)
        for item in current:
            for tag in item.get("tags") or ["untagged"]:
                tagged[tag].append(item)
            if item.get("group_name"):
                tagged[f"group:{item['group_name']}"].append(item)
        coverage = top_ten_coverage(positions)
        visibility = weighted_visibility(positions)
        empty = not keywords
        return {
            "project": project,
            "tracked_keyword_count": len(keywords),
            "empty": empty,
            "empty_message": (
                "Add a tracked keyword first. Creating a project or crawling the domain does not add rankings."
                if empty
                else None
            ),
            "current_ranking_report": current,
            "competitors": competitors,
            "position_changes_report": changes,
            "ranking_history_report": history,
            "competitor_comparison_report": competitor_report,
            "ranking_distribution_report": ranking_distribution(positions),
            "serp_features_report": [
                item for item in current if item.get("serp_features") or item.get("featured_snippet") or item.get("local_pack")
            ],
            "visibility_report": visibility,
            "top_ten_coverage": coverage,
            "share_of_voice_report": share_of_voice(domain_positions),
            "tagged_keyword_group_report": tagged,
            "disclaimer": (
                "Top-ten coverage and weighted visibility are different metrics. "
                "Unavailable rankings are not treated as fabricated positions."
            ),
        }

    async def create_alert(self, project_id: str, user_id: str, threshold: int, tracked_keyword_id: str | None) -> dict[str, Any]:
        await self.require_project(project_id, user_id)
        if tracked_keyword_id:
            tracked = await self.repo.list_tracked_keywords(project_id)
            if not any(str(item.get("id")) == str(tracked_keyword_id) for item in tracked):
                raise Module01Error("Tracked keyword not found")
        return await self.repo.create_alert(
            project_id=project_id,
            tracked_keyword_id=tracked_keyword_id,
            threshold=threshold,
        )

    async def evaluate_alerts(self, project_id: str) -> list[dict[str, Any]]:
        alerts, rankings, project = await asyncio.gather(
            self.repo.list_alerts(project_id),
            self.repo.list_rankings(project_id),
            self.repo.get_rank_project(project_id),
        )
        if not project:
            return []
        latest = _latest_positions(rankings, project["domain"])
        history_by_keyword: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rankings:
            if row.get("domain") == project["domain"] and row.get("source") != "ranking_source_unavailable":
                history_by_keyword[str(row["tracked_keyword_id"])].append(row)
        events = []
        for alert in alerts:
            if alert.get("enabled") is False:
                continue
            keyword_ids = [alert["tracked_keyword_id"]] if alert.get("tracked_keyword_id") else list(latest)
            sides = _parse_alert_sides(alert.get("last_side"))
            for keyword_id in keyword_ids:
                row = latest.get(str(keyword_id))
                position = _ranking_position(row)
                side = alert_side(position, int(alert["threshold"]))
                if side is None:
                    continue
                previous = sides.get(str(keyword_id))
                if previous is None and alert.get("tracked_keyword_id"):
                    previous = sides.get("__legacy__")
                series = history_by_keyword.get(str(keyword_id)) or []
                previous_position = _ranking_position(series[1]) if len(series) >= 2 else None
                if previous and previous != side:
                    events.append(
                        await self.repo.add_alert_event(
                            alert_id=alert["id"],
                            project_id=project_id,
                            tracked_keyword_id=keyword_id,
                            previous_position=previous_position,
                            current_position=position,
                            threshold=alert["threshold"],
                            message=f"Keyword crossed ranking threshold {alert['threshold']}",
                        )
                    )
                sides[str(keyword_id)] = side
            encoded = json.dumps(sides, sort_keys=True)
            await self.repo.update_alert(alert["id"], last_side=encoded)
            alert["last_side"] = encoded
        return events

    async def create_list(self, user_id: str, name: str) -> dict[str, Any]:
        await self.ensure_ready()
        if not name.strip():
            raise Module01Error("List name is required")
        return await self.repo.create_list(user_id, name.strip())

    async def list_detail(self, list_id: str, user_id: str) -> dict[str, Any]:
        record = await self.repo.get_list(list_id)
        if not record or str(record.get("user_id")) != str(user_id):
            raise Module01Error("List not found")
        rows = await self.repo.list_list_items(list_id)
        keywords = await _public_keywords_by_id([str(row["keyword_id"]) for row in rows])
        items = [keywords[str(row["keyword_id"])] for row in rows if str(row["keyword_id"]) in keywords]
        return {**record, "items": items}

    async def import_list(self, list_id: str, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        detail = await self.list_detail(list_id, user_id)
        keywords: list[str] = []
        for item in payload.get("keywords") or []:
            if isinstance(item, str) and item.strip():
                keywords.append(item.strip())
        csv_text = str(payload.get("csv") or "").strip()
        if csv_text:
            reader = csv.DictReader(io.StringIO(csv_text))
            if reader.fieldnames:
                key = next((name for name in reader.fieldnames if name and name.strip().lower() in {"keyword", "keywords"}), reader.fieldnames[0])
                for row in reader:
                    value = str(row.get(key) or "").strip()
                    if value:
                        keywords.append(value)
            else:
                for line in csv_text.splitlines():
                    value = line.strip().strip(",")
                    if value and value.lower() != "keyword":
                        keywords.append(value)
        added = []
        seen: set[str] = set()
        explorer = get_keywords_explorer_service()
        existing = {str(item.get("normalized_keyword") or "") for item in detail.get("items") or []}
        for keyword in keywords:
            normalized = normalize_keyword(keyword)
            if not normalized or normalized in seen or normalized in existing:
                continue
            seen.add(normalized)
            saved = await explorer.save_keyword(keyword)
            added.append(await self.repo.add_list_item(detail["id"], str(saved["id"])))
        refreshed = await self.list_detail(list_id, user_id)
        return {"list": refreshed, "imported": len(added), "count": len(refreshed.get("items") or [])}

    async def export_list(self, list_id: str, user_id: str) -> dict[str, Any]:
        detail = await self.list_detail(list_id, user_id)
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["keyword", "normalized_keyword", "market", "language", "difficulty", "intent"])
        for item in detail["items"]:
            writer.writerow(
                [
                    item.get("keyword") or "",
                    item.get("normalized_keyword") or "",
                    item.get("market") or "",
                    item.get("language") or "",
                    "" if item.get("difficulty") is None else item.get("difficulty"),
                    item.get("intent") or "",
                ]
            )
        return {"filename": f"{detail['name']}.csv", "csv": output.getvalue(), "count": len(detail["items"])}

    async def create_strategy(self, user_id: str, name: str) -> dict[str, Any]:
        await self.ensure_ready()
        if not name.strip():
            raise Module01Error("Strategy name is required")
        return await self.repo.create_strategy(user_id, name.strip())

    async def strategy_detail(self, strategy_id: str, user_id: str) -> dict[str, Any]:
        strategy = await self.repo.get_strategy(strategy_id)
        if not strategy or str(strategy.get("user_id")) != str(user_id):
            raise Module01Error("Strategy not found")
        cluster_rows = await self.repo.list_strategy_clusters(strategy_id)
        item_rows = []
        for cluster in cluster_rows:
            item_rows.extend(
                [{**row, "_cluster_id": cluster["id"]} for row in await self.repo.list_strategy_items(cluster["id"])]
            )
        item_rows = [dict(row) for row in item_rows]
        keywords = await _public_keywords_by_id([str(row["keyword_id"]) for row in item_rows])
        items_by_cluster: dict[str, list[dict[str, Any]]] = {str(cluster["id"]): [] for cluster in cluster_rows}
        for row in item_rows:
            cluster_id = str(row.pop("_cluster_id"))
            items_by_cluster.setdefault(cluster_id, []).append(
                {**row, "keyword": keywords.get(str(row["keyword_id"]))}
            )
        clusters = [{**cluster, "items": items_by_cluster.get(str(cluster["id"])) or []} for cluster in cluster_rows]
        return {**strategy, "clusters": clusters}

    async def strategy_from_list(
        self,
        user_id: str,
        list_id: str,
        name: str | None = None,
    ) -> dict[str, Any]:
        detail = await self.list_detail(list_id, user_id)
        keywords = [item for item in (detail.get("items") or []) if item.get("id")]
        if not keywords:
            raise Module01Error("Add keywords to the list before building a strategy")
        prepared = []
        for item in keywords:
            prepared.append(
                {
                    **item,
                    "score": item.get("difficulty") or 0,
                    "intent": item.get("intent"),
                }
            )
        clusters = cluster_keywords(prepared)
        strategy_name = (name or "").strip() or f"{detail.get('name') or 'Keyword'} strategy"
        strategy = await self.create_strategy(user_id, strategy_name)
        created_clusters = []
        for index, cluster in enumerate(clusters):
            topic = generate_parent_topic(cluster)
            topic_name = str(topic.get("topic") or cluster.get("label") or f"Topic {index + 1}")
            members = cluster.get("keywords") or []
            pillar = members[0] if members else {}
            pillar_keyword = str(pillar.get("keyword") or topic_name)
            stored_cluster = await self.repo.add_strategy_cluster(
                strategy_id=strategy["id"],
                name=topic_name,
                pillar_keyword_id=pillar.get("id"),
                suggested_pillar_page=f"/{pillar_keyword.lower().replace(' ', '-')}",
            )
            for member_index, member in enumerate(members):
                keyword_id = member.get("id")
                if not keyword_id:
                    continue
                keyword_text = str(member.get("keyword") or member.get("normalized_keyword") or "")
                await self.repo.add_strategy_item(
                    cluster_id=stored_cluster["id"],
                    keyword_id=str(keyword_id),
                    role="pillar" if member_index == 0 else "supporting",
                    suggested_page=f"/{keyword_text.lower().replace(' ', '-')}" if keyword_text else None,
                )
            created_clusters.append(stored_cluster)
        payload = await self.strategy_detail(strategy["id"], user_id)
        payload["cluster_count"] = len(created_clusters)
        payload["source_list_id"] = detail["id"]
        payload["message"] = (
            f"Built {len(created_clusters)} topic(s) from {len(keywords)} saved keyword(s). "
            "Volume and CPC stay empty until Keyword Planner is connected."
        )
        return payload

    async def personal_kd(self, user_id: str | None, domain: str, keyword: str) -> dict[str, Any]:
        await self.ensure_ready()
        normalized_domain = normalize_domain(domain)
        normalized_keyword = normalize_keyword(keyword)
        if not normalized_domain or not normalized_keyword:
            raise Module01Error("Domain and keyword are required")
        ranking = await self.latest_rank_observation(user_id, normalized_domain, normalized_keyword)
        live_payload = None
        if not ranking:
            live_payload = await self._personal_kd_live_serp(normalized_keyword)
            ranking = self._rank_from_live_serp(normalized_domain, live_payload)
        organic_results = (live_payload or {}).get("organic_results") or []
        crawl = await self._ensure_personal_kd_pages(
            normalized_domain,
            normalized_keyword,
            ranking_url=(ranking or {}).get("ranking_url"),
            organic_results=organic_results,
        )
        harvest = await harvest_links_from_stored_pages(domain=normalized_domain)
        recrawl = await self._ensure_personal_kd_links(
            normalized_domain,
            ranking_url=(ranking or {}).get("ranking_url"),
        )
        if recrawl:
            harvest = await harvest_links_from_stored_pages(domain=normalized_domain)
            crawl = recrawl if not crawl or not crawl.get("started") else {**crawl, "link_recrawl": recrawl}
        inbound_crawl = await self._ensure_personal_kd_inbound_links(
            normalized_domain,
            normalized_keyword,
            organic_results=organic_results,
        )
        if inbound_crawl:
            harvest = await harvest_links_from_stored_pages(domain=normalized_domain)
            crawl = inbound_crawl if not crawl or not crawl.get("started") else {**crawl, "inbound_crawl": inbound_crawl}
        adapter = get_crawler_adapter()
        pages, links = await asyncio.gather(
            adapter.load_pages(),
            adapter.list_links(),
        )
        result = calculate_personal_kd(
            normalized_domain,
            normalized_keyword,
            pages,
            links,
            ranking_position=(ranking or {}).get("position"),
            ranking_status=(ranking or {}).get("position_status"),
        )
        if ranking:
            result.setdefault("site_inputs", {})["ranking_source"] = ranking.get("source") or "rank_tracker"
        if dataforseo_configured():
            try:
                kd_lookup = await dataforseo_keyword_difficulty_lookup(
                    [normalized_keyword],
                    market="US",
                )
            except Exception:
                kd_lookup = {}
            kd_item = (kd_lookup.get("items") or [None])[0] if kd_lookup.get("status") == "available" else None
            if kd_item and kd_item.get("difficulty") is not None:
                result["general_kd"] = float(kd_item["difficulty"])
                result["general_kd_status"] = "available"
                result["general_kd_method"] = kd_item.get("difficulty_method")
                result["general_kd_detail"] = {
                    "difficulty": float(kd_item["difficulty"]),
                    "difficulty_status": "available",
                    "difficulty_method": kd_item.get("difficulty_method"),
                    "disclaimer": kd_lookup.get("disclaimer"),
                }
        saved = await self.repo.save_personal_kd(
            user_id=user_id,
            domain=normalized_domain,
            keyword=keyword,
            normalized_keyword=normalized_keyword,
            general_kd=result["general_kd"],
            personal_kd=result["personal_kd"],
            factors=result["factors"],
            missing_signals=result["missing_signals"],
            recommendation=result["recommendation"],
            method=result["method"],
        )
        return {
            **result,
            "id": saved.get("id"),
            "calculated_at": saved.get("calculated_at"),
            "crawl": crawl,
            "link_harvest": harvest,
        }

    async def personal_kd_history(self, user_id: str | None, domain: str | None = None) -> dict[str, Any]:
        await self.ensure_ready()
        normalized_domain = normalize_domain(domain) if domain else None
        records = await self.repo.list_personal_kd(user_id, normalized_domain)
        items = []
        for record in records:
            general = float(record["general_kd"]) if record.get("general_kd") is not None else None
            personal = float(record["personal_kd"]) if record.get("personal_kd") is not None else None
            delta = None
            if general is not None and personal is not None:
                delta = round(general - personal, 2)
            factors = record.get("factors") or {}
            def _factor_value(name: str) -> float | None:
                value = (factors.get(name) or {}).get("value")
                return float(value) if value is not None else None

            items.append(
                {
                    "id": record.get("id"),
                    "domain": record.get("domain"),
                    "keyword": record.get("keyword"),
                    "general_kd": general,
                    "personal_kd": personal,
                    "personal_delta": delta,
                    "topical_relevance": _factor_value("topical_relevance"),
                    "ranking_strength": _factor_value("ranking_strength"),
                    "missing_signals": record.get("missing_signals") or [],
                    "recommendation": record.get("recommendation"),
                    "calculated_at": record.get("calculated_at"),
                }
            )
        items.sort(key=lambda item: (item["personal_kd"] is None, item["personal_kd"] or 0.0))
        return {"items": items, "count": len(items), "domain": normalized_domain}

    async def run_cannibalization(self, user_id: str | None, domain: str) -> dict[str, Any]:
        await self.ensure_ready()
        normalized = canonical_report_domain(normalize_domain(domain) or "")
        if not normalized:
            raise Module01Error("Invalid domain")
        pages = await get_crawler_adapter().pages_for_domain(normalized)
        indexed_urls = [str(page.get("url") or "") for page in pages if page.get("url")]
        if not pages:
            return {
                "status": "no_crawler_data",
                "domain": normalized,
                "cases": [],
                "pages_indexed": 0,
                "indexed_urls": [],
                "message": (
                    f"No pages are saved for {normalized} yet. "
                    "Click Save pages from this website first, then check again."
                ),
            }
        detected = detect_cannibalization(normalized, pages)
        ranking_lookup = await self.ranking_urls_for_domain(user_id, normalized)
        live_serp = await self._live_serp_ranks_for_cannibal(normalized, detected)
        stored = []
        for case in detected:
            urls_payload = []
            ranked_urls = 0
            live_hits = live_serp.get(normalize_keyword(case["normalized_keyword"])) or {}
            for item in case["urls"]:
                page_url = canonical_ranking_url(item.get("url"))
                rank = ranking_lookup.get((page_url, normalize_keyword(case["normalized_keyword"])))
                live_hit = live_hits.get(page_url)
                if live_hit and live_hit.get("position") is not None:
                    rank = {
                        "position": live_hit.get("position"),
                        "position_status": "ranked",
                        "source": live_hit.get("provider"),
                    }
                if rank:
                    ranked_urls += 1
                urls_payload.append(
                    {
                        **item,
                        "ranking_position": None if not rank else rank.get("position"),
                        "ranking_status": "unavailable" if not rank else rank.get("position_status") or "ranked",
                    }
                )
            extra_live = [
                hit
                for url_key, hit in live_hits.items()
                if url_key not in {canonical_ranking_url(item.get("url")) for item in case["urls"]}
            ]
            evidence = {
                **case["evidence"],
                "ranking_data": "available" if ranked_urls else "unavailable",
            }
            if live_hits:
                evidence["ranking_source"] = next(
                    (hit.get("provider") for hit in live_hits.values() if hit.get("provider")),
                    None,
                )
            if extra_live:
                evidence["extra_ranking_urls"] = [
                    {"url": hit.get("url"), "position": hit.get("position")}
                    for hit in extra_live
                    if hit.get("url")
                ]
            record = await self.repo.upsert_cannibal_case(
                user_id=user_id,
                domain=normalized,
                keyword=case["keyword"],
                normalized_keyword=case["normalized_keyword"],
                similarity=case["similarity"],
                severity=case["severity"],
                evidence=evidence,
            )
            urls = await self.repo.replace_cannibal_urls(record["id"], urls_payload)
            await self.repo.add_cannibal_history(record["id"], {"urls": urls, "similarity": case["similarity"]})
            stored.append({**record, "competing_urls": urls})
        detected_keywords = {case["normalized_keyword"] for case in detected}
        for existing in await self.repo.list_cannibal_cases(None, user_id):
            existing_domain = canonical_report_domain(str(existing.get("domain") or ""))
            if existing_domain != normalized:
                continue
            if existing.get("review_status") == "dismissed":
                continue
            if (
                existing.get("normalized_keyword") in detected_keywords
                and str(existing.get("domain") or "") == normalized
            ):
                continue
            await self.repo.update_cannibal_case(
                str(existing["id"]),
                review_status="dismissed",
                notes="No longer detected on re-analyze.",
            )
        page_word = "page" if len(pages) == 1 else "pages"
        case_word = "case" if len(stored) == 1 else "cases"
        if stored:
            message = f"Checked {len(pages)} saved {page_word} for {normalized}. Found {len(stored)} cannibalization {case_word}."
        else:
            message = f"Checked {len(pages)} saved {page_word} for {normalized}. No cannibalization cases were found."
        if ranking_source_available() and live_serp:
            message = (
                f"{message} Live Google positions were overlaid from "
                "SerpAPI or DataForSEO when they were available."
            )
        elif ranking_source_available():
            message = (
                f"{message} A ranking source is connected, but live positions stayed unavailable "
                "and were not invented."
            )
        if len(pages) < 2:
            message = (
                f"Only {len(pages)} saved {page_word} for {normalized}. "
                "The report needs at least 2 pages to compare, so no result is available yet. "
                "Save more pages from this website first."
            )
        return {
            "status": "ok",
            "domain": normalized,
            "count": len(stored),
            "cases": stored,
            "pages_indexed": len(pages),
            "indexed_urls": indexed_urls[:12],
            "message": message,
        }

    async def create_map_project(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        await self.ensure_ready()
        grid_size = int(payload.get("grid_size") or 5)
        radius = float(payload.get("radius_km") or 0)
        keywords = []
        for item in [payload.get("keyword"), *(payload.get("keywords") or [])]:
            normalized = (item or "").strip()
            if normalized and normalized not in keywords:
                keywords.append(normalized)
        if not keywords:
            raise Module01Error("At least one local keyword is required")
        points = generate_grid(
            float(payload["latitude"]),
            float(payload["longitude"]),
            radius,
            grid_size,
        )
        project = await self.repo.create_map_project(
            user_id=user_id,
            business_name=payload.get("business_name"),
            domain=payload.get("domain"),
            keyword=keywords[0],
            keywords=keywords,
            location_label=payload.get("location_label"),
            latitude=float(payload["latitude"]),
            longitude=float(payload["longitude"]),
            radius_km=radius,
            grid_size=grid_size,
        )
        stored_points = []
        stored_results = []
        for point in points:
            saved_point = await self.repo.add_map_point(project_id=project["id"], **point)
            stored_points.append(saved_point)
            for keyword in keywords:
                stored_results.append(
                    await self.repo.add_map_result(
                        project_id=project["id"],
                        grid_point_id=saved_point["id"],
                        keyword=keyword,
                        position=None,
                        position_status="unavailable",
                        source="maps_source_unavailable" if not maps_source_available() else "maps_provider",
                    )
                )
        return {
            **project,
            "grid": stored_points,
            "results": stored_results,
            "ranking_status": "unavailable",
            "message": (
                "Grid coordinates were stored. Click Check map rankings to fetch live Google Maps positions."
                if maps_source_available()
                else (
                    "Grid coordinates were stored. Rankings stay unavailable until SERP_API_KEY "
                    "or DATAFORSEO_API_KEY is set for Google Maps checks."
                )
            ),
        }

    async def map_detail(self, project_id: str, user_id: str, keyword: str | None = None, tracked_on: str | None = None) -> dict[str, Any]:
        project = await self.repo.get_map_project(project_id)
        if not project or str(project.get("user_id")) != str(user_id):
            raise Module01Error("Map project not found")
        keywords = project.get("keywords") or [project.get("keyword")]
        if isinstance(keywords, str):
            keywords = [keywords]
        selected = keyword or project.get("keyword")
        points = await self.repo.list_map_points(project_id)
        results = await self.repo.list_map_results(project_id)
        ordered = sorted(
            enumerate(results),
            key=lambda pair: (str(pair[1].get("tracked_at") or ""), pair[0]),
            reverse=True,
        )
        by_point: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for _, row in ordered:
            if selected and row.get("keyword") != selected:
                continue
            if tracked_on and str(row.get("tracked_at") or "")[:10] != tracked_on:
                continue
            if row.get("grid_point_id"):
                by_point[str(row["grid_point_id"])].append(row)
        latest: dict[str, dict[str, Any]] = {}
        for point_id, rows in by_point.items():
            explicit = [row for row in rows if row.get("source") != "maps_source_unavailable"]
            latest[point_id] = (explicit or rows)[0]
        cells = []
        for point in points:
            result = latest.get(str(point["id"])) or {}
            cells.append(
                {
                    **point,
                    "keyword": selected,
                    "position": result.get("position"),
                    "position_status": result.get("position_status") or "unavailable",
                    "tracked_at": result.get("tracked_at"),
                    "source": result.get("source"),
                }
            )
        dates = sorted({str(row.get("tracked_at") or "")[:10] for row in results if row.get("tracked_at")})
        return {
            **project,
            "keyword": selected,
            "keywords": keywords,
            "cells": cells,
            "history": results,
            "available_dates": dates,
            "disclaimer": (
                "Unavailable cells mean no authorized Maps ranking was collected. "
                "They are not treated as positions outside the tracked range."
            ),
        }

    async def import_map_rankings(
        self,
        project_id: str,
        user_id: str,
        rows: list[dict[str, Any]],
        source: str,
    ) -> dict[str, Any]:
        project = await self.map_detail(project_id, user_id)
        source = require_import_source(source)
        points = {(int(item["row_index"]), int(item["col_index"])): item for item in await self.repo.list_map_points(project_id)}
        stored = []
        for row in rows:
            point = points.get((int(row["row_index"]), int(row["col_index"])))
            if not point:
                continue
            raw_position = row.get("position")
            position: int | None = None
            if raw_position is not None:
                if isinstance(raw_position, bool) or not isinstance(raw_position, (int, float)):
                    raise Module01Error("Maps ranking position must be a positive integer or null")
                if float(raw_position) != int(raw_position) or int(raw_position) < 1:
                    raise Module01Error("Maps ranking position must be a positive integer or null")
                position = int(raw_position)
            stored.append(
                await self.repo.add_map_result(
                    project_id=project_id,
                    grid_point_id=point["id"],
                    keyword=row.get("keyword") or project["keyword"],
                    position=position,
                    position_status=row.get("position_status")
                    or ("ranked" if position is not None else "unavailable"),
                    source=source,
                    tracked_at=row.get("tracked_at"),
                )
            )
        return {"imported": len(stored), "results": stored}

    async def compare_map_dates(self, project_id: str, user_id: str, date_a: str, date_b: str, keyword: str | None = None) -> dict[str, Any]:
        left = await self.map_detail(project_id, user_id, keyword=keyword, tracked_on=date_a)
        right = await self.map_detail(project_id, user_id, keyword=keyword, tracked_on=date_b)
        comparison = []
        right_by_point = {str(cell["id"]): cell for cell in right["cells"]}
        for cell in left["cells"]:
            other = right_by_point.get(str(cell["id"])) or {}
            comparison.append(
                {
                    "grid_point_id": cell["id"],
                    "row_index": cell["row_index"],
                    "col_index": cell["col_index"],
                    "latitude": cell["latitude"],
                    "longitude": cell["longitude"],
                    "date_a": date_a,
                    "date_b": date_b,
                    "position_a": cell.get("position"),
                    "position_b": other.get("position"),
                    "status_a": cell.get("position_status"),
                    "status_b": other.get("position_status") or "unavailable",
                }
            )
        return {"project_id": project_id, "keyword": left["keyword"], "radius_km": left.get("radius_km"), "cells": comparison}

    async def check_map_rankings(
        self,
        project_id: str,
        user_id: str,
        keyword: str | None = None,
    ) -> dict[str, Any]:
        project = await self.repo.get_map_project(project_id)
        if not project or str(project.get("user_id")) != str(user_id):
            raise Module01Error("Map project not found")
        selected = (keyword or project.get("keyword") or "").strip()
        if not selected:
            raise Module01Error("A local keyword is required to check Google Maps ranks")
        domain = (project.get("domain") or "").strip() or None
        business_name = (project.get("business_name") or "").strip() or None
        if not domain and not business_name:
            raise Module01Error("Add a business domain or business name before checking Google Maps ranks")
        if not maps_source_available():
            detail = await self.map_detail(project_id, user_id, keyword=selected)
            detail["ranking_status"] = "unavailable"
            detail["checked"] = 0
            detail["ranked_cells"] = 0
            detail["message"] = (
                "No Maps ranking source is connected. Map ranks stay unavailable and are not invented. "
                "Add SERP_API_KEY or DATAFORSEO_API_KEY in backend/.env, then check again."
            )
            return detail

        points = await self.repo.list_map_points(project_id)
        semaphore = asyncio.Semaphore(3)

        async def check_point(point: dict[str, Any]) -> tuple[dict[str, Any], int | None, str, str]:
            async with semaphore:
                try:
                    payload = await live_google_maps(
                        selected,
                        latitude=float(point["latitude"]),
                        longitude=float(point["longitude"]),
                    )
                except (ValueError, TypeError):
                    return point, None, "unavailable", "maps_source_unavailable"
            provider = str(payload.get("provider") or "maps")
            source = f"{provider}_google_maps"
            if payload.get("status") != "available":
                return point, None, "unavailable", source
            match = find_maps_ranking(
                payload.get("local_results") or [],
                domain=domain,
                business_name=business_name,
            )
            if match and match.get("position"):
                return point, int(match["position"]), "ranked", source
            return point, None, "not_in_top_results", source

        outcomes = await asyncio.gather(*[check_point(point) for point in points])
        stored = []
        for point, position, status, source in outcomes:
            stored.append(
                await self.repo.add_map_result(
                    project_id=project_id,
                    grid_point_id=point["id"],
                    keyword=selected,
                    position=position,
                    position_status=status,
                    source=source,
                )
            )
        detail = await self.map_detail(project_id, user_id, keyword=selected)
        ranked = sum(1 for cell in detail["cells"] if cell.get("position") is not None)
        missing = sum(1 for cell in detail["cells"] if cell.get("position_status") == "not_in_top_results")
        unavailable = sum(1 for cell in detail["cells"] if cell.get("position_status") == "unavailable")
        detail["ranking_status"] = "observed" if ranked else "unavailable"
        detail["checked"] = len(stored)
        detail["ranked_cells"] = ranked
        detail["results"] = stored
        detail["message"] = (
            f"Checked {len(stored)} Google Maps points for {selected}. "
            f"Found a rank in {ranked} cells. "
            f"{missing} cells did not show this business in the returned Maps results. "
            f"{unavailable} cells stayed unavailable."
        )
        return detail

    async def gsc_status(self, user_id: str) -> dict[str, Any]:
        return {
            "connected": gsc_source_available(),
            "properties": await self.repo.list_gsc_properties(user_id),
            "integration": integration_status()["providers"]["google_search_console"],
        }

    async def _gsc_clicks_for_keyword(self, keyword: str | None) -> int | None:
        key = normalize_keyword(str(keyword or ""))
        if not key:
            return None
        total = 0
        found = False
        for row in await self.repo.list_gsc_query_rows():
            if normalize_keyword(str(row.get("query") or "")) != key:
                continue
            if row.get("page"):
                continue
            found = True
            total += int(row.get("clicks") or 0)
        return total if found else None

    async def refresh_gsc_metrics(
        self,
        property_id: str,
        user_id: str,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        from modules.module_01_keyword_research.shared_services.google_search_console import (
            GoogleSearchConsoleApiError,
            fetch_gsc_performance_rows,
            gsc_configured,
        )

        property_row = await self.require_gsc_property(property_id, user_id)
        if not gsc_configured():
            return {
                "status": "unavailable",
                "imported": 0,
                "report": await self.gsc_reports(property_id, user_id, start=start, end=end),
                "message": (
                    "Search Console credentials are missing. GSC rows stay unavailable and are not invented. "
                    "Add GSC_CLIENT_ID, GSC_CLIENT_SECRET, and GSC_REFRESH_TOKEN in backend/.env."
                ),
            }
        try:
            payload = await fetch_gsc_performance_rows(
                str(property_row.get("property_url") or ""),
                start=start,
                end=end,
            )
        except GoogleSearchConsoleApiError as exc:
            raise Module01Error(str(exc)) from exc
        if payload.get("status") != "available":
            return {
                "status": payload.get("status") or "unavailable",
                "imported": 0,
                "report": await self.gsc_reports(property_id, user_id, start=start, end=end),
                "message": payload.get("message"),
            }
        stored = await self.repo.replace_gsc_rows(
            property_id,
            "google_search_console_api",
            payload.get("rows") or [],
        )
        if payload.get("totals"):
            await self.repo.save_gsc_totals(property_id, payload["totals"])
        await self.repo.upsert_gsc_property(user_id, str(property_row.get("property_url")), "connected")
        report = await self.gsc_reports(property_id, user_id, start=start, end=end, totals=payload.get("totals"))
        return {
            "status": "available",
            "imported": len(stored),
            "date_range": payload.get("date_range"),
            "report": report,
            "message": payload.get("message"),
        }

    async def analyze_gsc_rows(self, rows: list[dict[str, Any]], totals: dict[str, Any] | None = None) -> dict[str, Any]:
        visible = [row for row in rows if row.get("query")]
        visible_clicks = sum(int(row.get("clicks") or 0) for row in visible)
        visible_impressions = sum(int(row.get("impressions") or 0) for row in visible)
        totals = totals or {}
        analyzed = []
        for row in rows:
            analyzed.append({**row, **ctr(row.get("clicks"), row.get("impressions"))})
        return {
            "rows": analyzed,
            "hidden_queries": hidden_query_gap(
                totals.get("clicks"),
                totals.get("impressions"),
                visible_clicks,
                visible_impressions,
            ),
            "source": "provided_gsc_rows",
            "disclaimer": "CTR is calculated from supplied clicks and impressions. No GSC data is invented.",
        }

    async def collect_analytics_event(self, site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        site = await self.repo.get_analytics_site(site_id)
        if not site:
            raise Module01Error("Analytics site not found")
        if not payload.get("event_name"):
            raise Module01Error("event_name is required")
        occurred_at = payload.get("occurred_at")
        existing = await self.repo.list_analytics_events(site_id)
        for event in existing:
            same_identity = (
                str(event.get("event_name") or "") == str(payload.get("event_name") or "")
                and str(event.get("session_id") or "") == str(payload.get("session_id") or "")
                and str(event.get("visitor_id") or "") == str(payload.get("visitor_id") or "")
                and str(event.get("page_url") or "") == str(payload.get("page_url") or "")
            )
            if not same_identity:
                continue
            if occurred_at and str(event.get("occurred_at") or "") == str(occurred_at):
                return {**event, "duplicate": True}
            if not occurred_at and event.get("occurred_at"):
                try:
                    previous = datetime.fromisoformat(str(event.get("occurred_at")).replace("Z", "+00:00"))
                    if previous.tzinfo is None:
                        previous = previous.replace(tzinfo=timezone.utc)
                    if (datetime.now(timezone.utc) - previous).total_seconds() <= 2:
                        return {**event, "duplicate": True}
                except ValueError:
                    continue
        return await self.repo.add_analytics_event(site_id=site_id, **payload)

    async def analytics_dashboard(
        self,
        site_id: str,
        user_id: str,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        site = await self.repo.get_analytics_site(site_id)
        if not site or str(site.get("user_id")) != str(user_id):
            raise Module01Error("Analytics site not found")
        events = [
            event
            for event in await self.repo.list_analytics_events(site_id)
            if _in_range(event.get("occurred_at"), start, end)
        ]
        chronological = sorted(events, key=lambda event: str(event.get("occurred_at") or ""))
        pageviews = [event for event in chronological if event.get("event_name") == "page_view"]
        visitors = {event.get("visitor_id") for event in events if event.get("visitor_id")}
        sessions = {event.get("session_id") for event in events if event.get("session_id")}
        first_pageviews: dict[str, dict[str, Any]] = {}
        last_pageviews: dict[str, dict[str, Any]] = {}
        for event in pageviews:
            session_id = str(event.get("session_id") or event.get("visitor_id") or event.get("id") or "")
            first_pageviews.setdefault(session_id, event)
            last_pageviews[session_id] = event
        landing_events = list(first_pageviews.values()) or pageviews
        exit_events = [event for event in events if event.get("is_exit")] or list(last_pageviews.values())
        return {
            "site": site,
            "source": "first_party",
            "page_views": len(pageviews),
            "unique_visitors": len(visitors),
            "sessions": len(sessions),
            "traffic_sources": dict(Counter(event.get("source") or "direct" for event in events)),
            "referrers": dict(Counter(event.get("referrer") or "direct" for event in events)),
            "landing_pages": dict(Counter(event.get("page_url") or "/" for event in landing_events)),
            "exit_pages": dict(Counter(event.get("page_url") or "/" for event in exit_events)),
            "devices": dict(Counter(event.get("device") or "unknown" for event in events)),
            "browsers": dict(Counter(event.get("browser") or "unknown" for event in events)),
            "countries": dict(Counter(event.get("country") or "unknown" for event in events)),
            "custom_events": dict(Counter(event.get("event_name") for event in events if event.get("event_name") != "page_view")),
            "outbound_clicks": len([event for event in events if event.get("event_name") == "outbound_click"]),
            "conversions": len([event for event in events if event.get("is_conversion")]),
            "page_performance": dict(Counter(event.get("page_url") or "/" for event in pageviews)),
            "date_range": {"start": start, "end": end},
            "funnels": await self.funnel_reports(site_id, events),
            "ga_import": await self.ga_import_status(site_id),
            "disclaimer": "These figures come only from first-party events collected by this platform.",
        }

    async def funnel_reports(self, site_id: str, events: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        events = events if events is not None else await self.repo.list_analytics_events(site_id)
        reports = []
        chronological = sorted(events, key=lambda event: str(event.get("occurred_at") or ""))
        for funnel in await self.repo.list_funnels(site_id):
            steps = funnel.get("steps") or []
            sessions: dict[str, list[str]] = defaultdict(list)
            for event in chronological:
                session_id = event.get("session_id")
                if session_id:
                    sessions[str(session_id)].append(str(event.get("page_url") or event.get("event_name") or ""))
            counts = []
            for index, step in enumerate(steps):
                matched = 0
                for path in sessions.values():
                    cursor = 0
                    reached = True
                    for required in steps[: index + 1]:
                        try:
                            cursor = path.index(required, cursor) + 1
                        except ValueError:
                            reached = False
                            break
                    if reached:
                        matched += 1
                counts.append({"step": step, "sessions": matched})
            reports.append({"id": funnel.get("id"), "name": funnel.get("name"), "steps": counts})
        return reports

    async def ga_import_status(self, site_id: str) -> dict[str, Any]:
        from modules.module_01_keyword_research.shared_services.google_analytics import (
            ga_configured,
            ga_missing_fields,
            summarize_ga_rows,
        )

        rows = await self.repo.list_ga_rows(site_id)
        summary = summarize_ga_rows(rows)
        if rows:
            status = "imported"
            detail = "Google Analytics rows are stored separately from first-party events."
        elif ga_configured():
            status = "connected"
            detail = "Google Analytics is configured. Fetch live GA4 reports to load measured sessions and users."
        else:
            missing = ga_missing_fields()
            status = "disconnected"
            detail = (
                "Google Analytics import is unavailable until an authorized integration is connected. "
                + ("Missing: " + ", ".join(missing) + "." if missing else "")
            )
        return {
            "status": status,
            "detail": detail.strip(),
            "rows": rows,
            "totals": summary["totals"],
            "breakdowns": summary["breakdowns"],
            "source": "google_analytics",
            "configured": ga_configured(),
        }

    async def refresh_ga_metrics(
        self,
        site_id: str,
        user_id: str,
        start: str | None = None,
        end: str | None = None,
    ) -> dict[str, Any]:
        from modules.module_01_keyword_research.shared_services.google_analytics import (
            GoogleAnalyticsApiError,
            fetch_ga_dashboard_rows,
            ga_configured,
        )

        site = await self.repo.get_analytics_site(site_id)
        if not site or str(site.get("user_id")) != str(user_id):
            raise Module01Error("Analytics site not found")
        if not ga_configured():
            status = await self.ga_import_status(site_id)
            return {
                "status": "unavailable",
                "imported": 0,
                "rows": status["rows"],
                "message": status["detail"],
                "separated_from": "first_party",
            }
        try:
            payload = await fetch_ga_dashboard_rows(start=start, end=end)
        except GoogleAnalyticsApiError as exc:
            raise Module01Error(str(exc)) from exc
        stored = await self.repo.replace_ga_rows(
            site_id,
            "google_analytics_api",
            payload.get("rows") or [],
        )
        summary = await self.ga_import_status(site_id)
        return {
            "status": payload.get("status") or "available",
            "imported": len(stored),
            "property_id": payload.get("property_id"),
            "date_range": payload.get("date_range"),
            "rows": stored,
            "totals": summary["totals"],
            "breakdowns": summary["breakdowns"],
            "message": payload.get("message"),
            "separated_from": "first_party",
        }

    async def import_ga_rows(self, site_id: str, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        site = await self.repo.get_analytics_site(site_id)
        if not site or str(site.get("user_id")) != str(user_id):
            raise Module01Error("Analytics site not found")
        source = require_import_source(source)
        stored = []
        for row in rows:
            stored.append(
                await self.repo.add_ga_row(
                    site_id=site_id,
                    observed_date=row.get("observed_date"),
                    metric_name=row.get("metric_name") or "sessions",
                    dimension=row.get("dimension"),
                    dimension_value=row.get("dimension_value"),
                    metric_value=row.get("metric_value"),
                    source=source,
                )
            )
        return {"imported": len(stored), "rows": stored, "separated_from": "first_party"}

    async def require_gsc_property(self, property_id: str, user_id: str) -> dict[str, Any]:
        for item in await self.repo.list_gsc_properties(user_id):
            if str(item.get("id")) == str(property_id):
                return item
        raise Module01Error("GSC property not found")

    async def import_gsc_rows(
        self,
        property_id: str,
        user_id: str,
        rows: list[dict[str, Any]],
        source: str,
        totals: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        await self.require_gsc_property(property_id, user_id)
        source = require_import_source(source)
        stored = []
        for row in rows:
            calculated = ctr(row.get("clicks"), row.get("impressions"))
            observed_date = row.get("observed_date") or row.get("date")
            if not observed_date:
                raise Module01Error("GSC rows require an observed_date; dates are not invented")
            stored.append(
                await self.repo.add_gsc_row(
                    property_id=property_id,
                    observed_date=str(observed_date)[:10],
                    query=row.get("query"),
                    page=row.get("page"),
                    country=row.get("country"),
                    device=row.get("device"),
                    search_appearance=row.get("search_appearance"),
                    clicks=row.get("clicks"),
                    impressions=row.get("impressions"),
                    ctr=calculated.get("ctr"),
                    position=row.get("position"),
                    query_visibility=row.get("query_visibility") or ("anonymized" if not row.get("query") else "visible"),
                    source=source,
                )
            )
        if totals:
            await self.repo.save_gsc_totals(property_id, totals)
        report = await self.gsc_reports(property_id, user_id, totals=totals)
        return {"imported": len(stored), "report": report}

    async def gsc_reports(
        self,
        property_id: str,
        user_id: str,
        start: str | None = None,
        end: str | None = None,
        compare_start: str | None = None,
        compare_end: str | None = None,
        brand_terms: list[str] | None = None,
        totals: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        property_row = await self.require_gsc_property(property_id, user_id)
        if totals is None and (
            property_row.get("last_total_clicks") is not None or property_row.get("last_total_impressions") is not None
        ):
            totals = {
                "clicks": property_row.get("last_total_clicks"),
                "impressions": property_row.get("last_total_impressions"),
            }
        rows = [
            row
            for row in await self.repo.list_gsc_rows(property_id)
            if _in_range(str(row.get("observed_date") or ""), start, end)
        ]
        analyzed = await self.analyze_gsc_rows(rows, totals)
        queries = [row for row in analyzed["rows"] if row.get("query")]
        pages = [row for row in analyzed["rows"] if row.get("page")]
        brand_terms = [term.lower() for term in (brand_terms or []) if term]
        branded = [
            row
            for row in queries
            if any(phrase_matches(term, row.get("query")) or term in tokenize(row.get("query")) for term in brand_terms)
        ]
        non_branded = [row for row in queries if row not in branded] if brand_terms else queries
        comparison = None
        if compare_start or compare_end:
            previous = [
                row
                for row in await self.repo.list_gsc_rows(property_id)
                if _in_range(str(row.get("observed_date") or ""), compare_start, compare_end)
            ]
            comparison = self._gsc_comparison(queries, [row for row in previous if row.get("query")])
        return {
            "property": property_row,
            "connected": gsc_source_available(),
            "search_performance_report": {
                "clicks": analyzed["hidden_queries"]["visible_query_clicks"]
                if not totals
                else totals.get("clicks"),
                "impressions": analyzed["hidden_queries"]["visible_query_impressions"]
                if not totals
                else totals.get("impressions"),
                "note": "Property totals come from the supplied GSC totals when present. Visible query rows may not add up to those totals.",
                **weighted_average_position(queries or analyzed["rows"]),
            },
            "query_performance_report": sorted(queries, key=lambda item: int(item.get("clicks") or 0), reverse=True),
            "page_performance_report": sorted(pages, key=lambda item: int(item.get("clicks") or 0), reverse=True),
            "ctr_report": [{"query": row.get("query"), "page": row.get("page"), "ctr": row.get("ctr")} for row in analyzed["rows"]],
            "device_report": self._group_sum(analyzed["rows"], "device"),
            "country_report": self._group_sum(analyzed["rows"], "country"),
            "search_appearance_report": self._group_sum(analyzed["rows"], "search_appearance"),
            "date_trends": self._group_sum(analyzed["rows"], "observed_date"),
            "top_queries": sorted(queries, key=lambda item: int(item.get("clicks") or 0), reverse=True)[:20],
            "top_pages": sorted(pages, key=lambda item: int(item.get("clicks") or 0), reverse=True)[:20],
            "branded_queries": branded,
            "non_branded_queries": non_branded,
            "comparison": comparison,
            "hidden_queries": analyzed["hidden_queries"],
            "disclaimer": analyzed["disclaimer"],
        }

    def _group_sum(self, rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            label = str(row.get(key) or "unknown")
            bucket = grouped.setdefault(label, {"clicks": 0, "impressions": 0})
            bucket["clicks"] += int(row.get("clicks") or 0)
            bucket["impressions"] += int(row.get("impressions") or 0)
            bucket.update(ctr(bucket["clicks"], bucket["impressions"]))
        return grouped

    def _gsc_comparison(self, current: list[dict[str, Any]], previous: list[dict[str, Any]]) -> dict[str, Any]:
        def totals(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
            grouped: dict[str, int] = defaultdict(int)
            for row in rows:
                grouped[str(row.get(key) or "")] += int(row.get("clicks") or 0)
            return grouped

        current_queries = totals(current, "query")
        previous_queries = totals(previous, "query")
        current_pages = totals(current, "page")
        previous_pages = totals(previous, "page")
        return {
            "declining_queries": [
                {"query": key, "previous_clicks": previous_queries[key], "current_clicks": current_queries.get(key, 0)}
                for key in previous_queries
                if current_queries.get(key, 0) < previous_queries[key]
            ],
            "new_queries": [key for key in current_queries if key and key not in previous_queries],
            "lost_queries": [key for key in previous_queries if key and key not in current_queries],
            "declining_pages": [
                {"page": key, "previous_clicks": previous_pages[key], "current_clicks": current_pages.get(key, 0)}
                for key in previous_pages
                if current_pages.get(key, 0) < previous_pages[key]
            ],
        }

    async def latest_rank_observation(self, user_id: str | None, domain: str, keyword: str) -> dict[str, Any] | None:
        if not user_id:
            return None
        for project in await self.repo.list_rank_projects(user_id):
            project_domain = str(project.get("domain") or "")
            if not domain_matches(project_domain, domain) and not domain_matches(domain, project_domain):
                continue
            tracked = {
                item["normalized_keyword"]: item
                for item in await self.repo.list_tracked_keywords(project["id"])
            }
            match = tracked.get(keyword)
            if not match:
                continue
            latest = _latest_positions(await self.repo.list_rankings(project["id"]), project_domain)
            row = latest.get(str(match["id"]))
            if not row or row.get("source") == "ranking_source_unavailable" or row.get("position_status") == "unavailable":
                continue
            position = None
            if row.get("position") is not None:
                position = int(row["position"])
            return {
                "position": position,
                "position_status": row.get("position_status") or ("ranked" if position is not None else "not_in_top_results"),
                "ranking_url": row.get("ranking_url"),
                "project_domain": project_domain,
                "source": "rank_tracker",
            }
        return None

    async def _personal_kd_live_serp(self, keyword: str) -> dict[str, Any] | None:
        if not ranking_source_available():
            return None
        try:
            payload = await live_google_organic(keyword, num=100)
        except ValueError:
            return None
        if not isinstance(payload, dict):
            return None
        return payload

    def _rank_from_live_serp(self, domain: str, payload: dict[str, Any] | None) -> dict[str, Any] | None:
        if not payload or payload.get("status") != "available":
            return None
        organic = payload.get("organic_results") or []
        if not organic:
            return None
        match = find_domain_ranking(organic, domain)
        provider = str(payload.get("provider") or "live_serp")
        if match and match.get("position") is not None:
            return {
                "position": int(match["position"]),
                "position_status": "ranked",
                "ranking_url": match.get("url"),
                "source": provider,
            }
        return {
            "position": None,
            "position_status": "not_in_top_results",
            "ranking_url": None,
            "source": provider,
        }

    async def latest_rank_position(self, user_id: str | None, domain: str, keyword: str) -> int | None:
        observation = await self.latest_rank_observation(user_id, domain, keyword)
        if not observation or observation.get("position") is None:
            return None
        return int(observation["position"])

    async def _ensure_personal_kd_pages(
        self,
        domain: str,
        keyword: str,
        *,
        ranking_url: str | None = None,
        organic_results: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        if not auto_crawl_enabled():
            return None
        adapter = get_crawler_adapter()
        pages = await adapter.load_pages()
        domain_pages = [
            page
            for page in pages
            if domain_matches(page.get("hostname"), domain) or url_matches_domain(page.get("url"), domain)
        ]
        general = calculate_difficulty(keyword, pages, await adapter.list_links())
        needs_domain_pages = not domain_pages
        needs_query_pages = general.get("difficulty") is None
        if not needs_domain_pages and not needs_query_pages:
            return {
                "started": False,
                "message": "Indexed pages already cover this domain and query.",
                "indexed_urls": [],
            }
        urls: list[str] = []
        if needs_domain_pages:
            urls.append(f"https://{domain}")
            if ranking_url:
                urls.append(str(ranking_url))
        if needs_query_pages:
            serp_urls = await self._personal_kd_query_urls(keyword, organic_results=organic_results)
            urls.extend(serp_urls)
            if ranking_url:
                urls.append(str(ranking_url))
            if f"https://{domain}" not in urls:
                urls.append(f"https://{domain}")
        unique_urls: list[str] = []
        for url in urls:
            if url and url not in unique_urls:
                unique_urls.append(url)
        if not unique_urls:
            return {
                "started": False,
                "message": "No crawlable URLs were found for this domain and query.",
                "indexed_urls": [],
            }
        result = await crawl_seed_urls(unique_urls)
        return result

    async def _ensure_personal_kd_links(
        self,
        domain: str,
        *,
        ranking_url: str | None = None,
    ) -> dict[str, Any] | None:
        if not auto_crawl_enabled():
            return None
        adapter = get_crawler_adapter()
        pages, links = await asyncio.gather(adapter.load_pages(), adapter.list_links())
        domain_pages = [
            page
            for page in pages
            if domain_matches(page.get("hostname"), domain) or url_matches_domain(page.get("url"), domain)
        ]
        if not domain_pages:
            return None
        outbound = [
            link
            for link in links
            if url_matches_domain(link.get("source_url"), domain)
        ]
        if outbound:
            return None
        pages_with_html = [page for page in domain_pages if page.get("html")]
        if pages_with_html:
            return None
        urls = [str(page.get("url") or "") for page in domain_pages if page.get("url")]
        if ranking_url:
            urls.append(str(ranking_url))
        unique_urls: list[str] = []
        for url in urls:
            if url and url not in unique_urls:
                unique_urls.append(url)
        if not unique_urls:
            return None
        return await crawl_seed_urls(unique_urls[:5], wait_seconds=45.0)

    async def _ensure_personal_kd_inbound_links(
        self,
        domain: str,
        keyword: str,
        *,
        organic_results: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any] | None:
        if not auto_crawl_enabled():
            return None
        adapter = get_crawler_adapter()
        links = await adapter.list_links()
        inbound = [
            link
            for link in links
            if url_matches_domain(link.get("target_url"), domain)
            and not url_matches_domain(link.get("source_url"), domain)
        ]
        if inbound:
            return None
        urls = await self._personal_kd_query_urls(keyword, organic_results=organic_results)
        if not urls:
            return None
        pages = await adapter.load_pages()
        indexed_urls = {normalize_url(str(page.get("url") or "")) or str(page.get("url") or "") for page in pages}
        indexed_hosts = {url_hostname(page.get("url")) for page in pages if page.get("url")}
        missing = []
        already_indexed = 0
        for url in urls[:5]:
            normalized = normalize_url(url) or url
            host = url_hostname(normalized)
            if normalized in indexed_urls or (host and host in indexed_hosts):
                already_indexed += 1
                continue
            missing.append(normalized)
        if already_indexed >= 2 or not missing:
            return None
        return await crawl_seed_urls(missing, wait_seconds=45.0)

    async def _live_serp_ranks_for_cannibal(
        self,
        domain: str,
        detected: list[dict[str, Any]],
        *,
        limit: int = 8,
    ) -> dict[str, dict[str, dict[str, Any]]]:
        """Overlay live Google positions onto crawler cannibalization cases. Never invents ranks."""
        lookup: dict[str, dict[str, dict[str, Any]]] = {}
        if not ranking_source_available() or not detected:
            return lookup
        seen: set[str] = set()
        keywords: list[str] = []
        for case in detected:
            key = normalize_keyword(case.get("normalized_keyword") or case.get("keyword"))
            if not key or key in seen:
                continue
            seen.add(key)
            keywords.append(str(case.get("keyword") or key))
            if len(keywords) >= limit:
                break
        for keyword in keywords:
            payload = await live_google_organic(keyword, num=20, market="US")
            organic = payload.get("organic_results") or []
            if payload.get("status") != "available" or not organic:
                continue
            hits = find_all_domain_rankings(organic, domain)
            if not hits:
                continue
            by_url: dict[str, dict[str, Any]] = {}
            for hit in hits:
                url_key = canonical_ranking_url(hit.get("url"))
                if not url_key:
                    continue
                by_url[url_key] = {
                    "url": hit.get("url"),
                    "position": hit.get("position"),
                    "provider": payload.get("provider"),
                }
            if by_url:
                lookup[normalize_keyword(keyword)] = by_url
        return lookup

    async def _personal_kd_query_urls(
        self,
        keyword: str,
        *,
        organic_results: list[dict[str, Any]] | None = None,
    ) -> list[str]:
        urls: list[str] = []
        rows = list(organic_results or [])
        if not rows and ranking_source_available():
            try:
                payload = await live_google_organic(keyword, num=10)
            except ValueError:
                payload = {}
            rows = list(payload.get("organic_results") or [])
        for row in rows:
            url = str((row or {}).get("url") or "").strip()
            if url:
                urls.append(url)
        if len(urls) < 5:
            try:
                urls.extend(await find_keyword_urls(keyword, limit=5))
            except Exception:
                pass
        unique: list[str] = []
        for url in urls:
            if url and url not in unique:
                unique.append(url)
        return unique[:10]

    async def ranking_urls_for_domain(
        self, user_id: str | None, domain: str
    ) -> dict[tuple[str, str], dict[str, Any]]:
        lookup: dict[tuple[str, str], dict[str, Any]] = {}
        if not user_id:
            return lookup
        for project in await self.repo.list_rank_projects(user_id):
            project_domain = str(project.get("domain") or "")
            if not domain_matches(project_domain, domain) and not domain_matches(domain, project_domain):
                continue
            keywords = {
                str(item["id"]): item
                for item in await self.repo.list_tracked_keywords(project["id"])
            }
            placeholders: dict[tuple[str, str], dict[str, Any]] = {}
            for row in await self.repo.list_rankings(project["id"]):
                row_domain = str(row.get("domain") or "")
                if not domain_matches(row_domain, domain) and not domain_matches(domain, row_domain):
                    continue
                url = canonical_ranking_url(row.get("ranking_url"))
                keyword = normalize_keyword(
                    (keywords.get(str(row.get("tracked_keyword_id"))) or {}).get("normalized_keyword")
                )
                if not url or not keyword:
                    continue
                key = (url, keyword)
                if row.get("source") == "ranking_source_unavailable" or row.get("position_status") == "unavailable":
                    placeholders.setdefault(key, row)
                    continue
                lookup.setdefault(key, row)
            for key, row in placeholders.items():
                lookup.setdefault(key, row)
        return lookup

    async def import_ai_mentions(self, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        source = require_import_source(source)
        stored = []
        for row in rows:
            stored.append(
                await self.repo.add_ai_mention(
                    user_id=user_id,
                    project_id=row.get("project_id"),
                    platform=row.get("platform") or "unknown",
                    prompt=row.get("prompt") or "",
                    mention_type=row.get("mention_type") or "brand",
                    brand=row.get("brand"),
                    cited_url=row.get("cited_url"),
                    competitor=row.get("competitor"),
                    citation=row.get("citation") or {},
                    source=source,
                    tracked_at=row.get("tracked_at"),
                )
            )
        return {
            "imported": len(stored),
            "mentions": stored,
            "disclaimer": "AI mentions are stored separately from Google ranking positions.",
        }

    async def check_ai_mention(
        self,
        user_id: str | None,
        prompt: str,
        brand: str | None = None,
        domain: str | None = None,
    ) -> dict[str, Any]:
        await self.ensure_ready()
        text = (prompt or "").strip()
        if not text:
            raise Module01Error("Prompt is required")
        try:
            result = await check_ai_answer(text, brand=brand, domain=domain)
        except GeminiApiError as exc:
            raise Module01Error(str(exc)) from exc
        if result.get("status") != "available":
            return result
        stored = await self.repo.add_ai_mention(
            user_id=user_id,
            platform=result.get("provider") or "gemini",
            prompt=text,
            mention_type=result["mention_type"],
            brand=(brand or "").strip() or None,
            cited_url=result.get("cited_url"),
            competitor=result.get("competitor"),
            citation={
                "answer": result.get("answer"),
                "snippet": result.get("snippet"),
                "model": result.get("model"),
                "sources": result.get("sources") or [],
                "citation_status": result.get("citation_status"),
                "grounding_note": result.get("grounding_note"),
            },
            source=result.get("provider") or "gemini",
        )
        return {**result, "mention": stored}

    async def ai_visibility(self, user_id: str) -> dict[str, Any]:
        mentions = await self.repo.list_ai_mentions(user_id)
        by_date: dict[str, int] = defaultdict(int)
        platforms: dict[str, int] = defaultdict(int)
        brand_mentions = 0
        for item in mentions:
            day = str(item.get("tracked_at") or "")[:10] or "unknown"
            by_date[day] += 1
            platforms[str(item.get("platform") or "unknown")] += 1
            if str(item.get("mention_type") or "").lower() in {"brand", "citation"}:
                brand_mentions += 1
        dates = sorted(day for day in by_date if day != "unknown")
        comparison = None
        if len(dates) >= 2:
            comparison = {
                "previous_date": dates[-2],
                "current_date": dates[-1],
                "previous_mentions": by_date[dates[-2]],
                "current_mentions": by_date[dates[-1]],
                "change": by_date[dates[-1]] - by_date[dates[-2]],
            }
        if ai_source_available():
            status = "connected"
        elif mentions:
            status = "imported"
        else:
            status = "unavailable"
        return {
            "status": status,
            "mentions": mentions,
            "mention_count": len(mentions),
            "brand_mentions": brand_mentions,
            "platforms": dict(platforms),
            "history": [{"date": day, "mentions": by_date[day]} for day in dates],
            "comparison": comparison,
            "disclaimer": (
                "AI answer mentions are stored separately from traditional Google ranking positions "
                "and are never combined into the same ranking metric."
            ),
        }


_service: KeywordResearchService | None = None


def get_keyword_research_service() -> KeywordResearchService:
    global _service
    if _service is None:
        _service = KeywordResearchService()
    return _service


def reset_keyword_research_service() -> KeywordResearchService:
    global _service
    _service = KeywordResearchService()
    return _service
