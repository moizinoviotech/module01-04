"""Keywords Explorer application service."""
from __future__ import annotations

import asyncio
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import DEFAULT_LANGUAGE, DEFAULT_MARKET
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.adapter import (
    get_crawler_adapter,
    reset_crawler_adapter,
)
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import (
    auto_crawl_enabled,
    crawl_for_keyword,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_verify import filter_verified_keywords
from modules.module_01_keyword_research.keywords_explorer.keyword_clustering import cluster_keywords
from modules.module_01_keyword_research.keywords_explorer.keyword_difficulty import (
    calculate_difficulty,
    index_links_by_target,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_extractor import (
    discover_keywords_from_pages,
    extract_from_page,
)
from modules.module_01_keyword_research.keywords_explorer.keyword_questions import extract_question_phrases
from modules.module_01_keyword_research.keywords_explorer.keyword_suggestions import generate_suggestions
from modules.module_01_keyword_research.keywords_explorer.related_keywords import find_related_keywords
from modules.module_01_keyword_research.keywords_explorer.metric_filters import matches_metric_filters, stored_metric
from modules.module_01_keyword_research.keywords_explorer.parent_topic import generate_parent_topics
from modules.module_01_keyword_research.keywords_explorer.repository import (
    KeywordRepositoryError,
    get_keyword_repository,
)
from modules.module_01_keyword_research.keywords_explorer.search_intent import classify_intent
from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    DATAFORSEO_DIFFICULTY_METHOD,
    DataForSeoApiError,
    dataforseo_configured,
    dataforseo_keyword_difficulty_lookup,
    dataforseo_keyword_ideas_lookup,
    dataforseo_keyword_metrics_lookup,
    dataforseo_missing_fields,
    index_dataforseo_keyword_metrics,
)
from modules.module_01_keyword_research.shared_services.google_ads import (
    GoogleAdsApiError,
    google_ads_configured,
    google_ads_missing_fields,
    index_keyword_metrics,
    keyword_metrics_lookup,
)
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    normalize_domain,
    normalize_keyword,
    parse_domain_input,
    phrase_matches,
    seed_keyword_matches,
    seed_tokens_match,
)
from urllib.parse import urlparse


METRIC_DISCLAIMER = (
    "Search volume, CPC, Google rankings, and Google demand are unavailable "
    "without an external measurement source. Calculated scores are internal estimates."
)


class KeywordsExplorerError(ValueError):
    """Raised for invalid Keywords Explorer input."""


def _page_ids_from_sources(sources: list[dict[str, Any]]) -> list[str]:
    return [str(item.get("page_id")) for item in sources if item.get("page_id")]


def validate_metric_ranges(
    *,
    min_difficulty: float | None = None,
    max_difficulty: float | None = None,
    min_volume: float | None = None,
    max_volume: float | None = None,
    min_cpc: float | None = None,
    max_cpc: float | None = None,
) -> None:
    pairs = (
        ("difficulty", min_difficulty, max_difficulty),
        ("volume", min_volume, max_volume),
        ("CPC", min_cpc, max_cpc),
    )
    for label, minimum, maximum in pairs:
        if minimum is not None and maximum is not None and float(minimum) > float(maximum):
            raise KeywordsExplorerError(f"Minimum {label} cannot be greater than maximum {label}")


def sort_keyword_rows(rows: list[dict[str, Any]], sort: str | None) -> list[dict[str, Any]]:
    key_name = sort or "keyword"
    reverse = key_name.startswith("-")
    field = key_name[1:] if reverse else key_name
    field_map = {
        "keyword": "normalized_keyword",
        "difficulty": "difficulty",
        "search_volume": "search_volume",
        "volume": "search_volume",
        "cpc": "cpc",
        "relevance": "relevance_score",
        "relevance_score": "relevance_score",
    }
    key = field_map.get(field, "normalized_keyword")
    numeric = key in {"difficulty", "search_volume", "cpc", "relevance_score"}
    present = [row for row in rows if row.get(key) is not None]
    missing = [row for row in rows if row.get(key) is None]
    if numeric:
        present.sort(key=lambda item: float(item.get(key) or 0), reverse=reverse)
    else:
        present.sort(key=lambda item: str(item.get(key) or "").lower(), reverse=reverse)
    return present + missing


def _domain_diagnostic_message(parsed: dict[str, Any], inspection: dict[str, Any]) -> str:
    host = parsed["hostname"]
    path = parsed.get("path") or ""
    start_url = parsed.get("start_url")
    if not inspection.get("domain_in_crawler"):
        return (
            f"No indexed crawler pages were found for {host}. "
            f"The domain is not present in the crawler database. "
            f"Requested start URL: {start_url}. "
            "Keywords Explorer will crawl this domain when automatic keyword crawl is enabled."
        )
    if int(inspection.get("url_count") or 0) and not int(inspection.get("page_count") or 0):
        return (
            f"The crawler knows {host} and has {inspection.get('url_count')} URL records, "
            f"but none of those URLs have a successfully processed page yet. "
            f"Crawl status counts: {inspection.get('crawl_status_counts')}. "
            "Keywords Explorer will crawl this domain when automatic keyword crawl is enabled."
        )
    if path and int(inspection.get("page_count") or 0) and not int(inspection.get("path_page_count") or 0):
        return (
            f"Indexed pages exist for {host}, but none match the requested path {path}. "
            f"Read {inspection.get('page_count')} indexed pages for this domain. "
            "Keywords Explorer will crawl this domain when automatic keyword crawl is enabled."
        )
    return (
        f"No indexed crawler pages were found for {host}. "
        "Keywords Explorer will crawl this domain when automatic keyword crawl is enabled."
    )


def _page_matches_path(page: dict[str, Any], path: str) -> bool:
    if not path:
        return True
    page_path = urlparse(str(page.get("url") or "")).path or "/"
    return page_path == path or page_path.startswith(f"{path}/") or page_path.rstrip("/") == path


def categorize_seed_keywords(seed: str, items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Split crawler-extracted keywords into matching, questions, long-tail, and related groups."""
    matching: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    long_tail: list[dict[str, Any]] = []
    related: list[dict[str, Any]] = []
    for item in items:
        keyword = str(item.get("normalized_keyword") or item.get("keyword") or "")
        tokens = keyword.split()
        if seed_keyword_matches(seed, keyword) or seed_tokens_match(seed, keyword) or phrase_matches(seed, keyword):
            matching.append(item)
        if tokens and tokens[0] in {"how", "what", "why", "when", "where", "who"} and len(tokens) >= 3:
            questions.append(item)
        if len(tokens) >= 3:
            long_tail.append(item)
        if keyword != seed:
            related.append(item)
    related_ranked = find_related_keywords(
        {"normalized_keyword": seed, "keyword": seed},
        related,
        limit=max(len(related), 1),
        min_score=10.0,
    )
    related_ids = {str(item.get("id") or item.get("normalized_keyword")) for item in related_ranked}
    related = [
        item
        for item in related
        if str(item.get("id") or item.get("normalized_keyword")) in related_ids
        or seed_keyword_matches(seed, str(item.get("normalized_keyword") or ""))
        or phrase_matches(seed, str(item.get("normalized_keyword") or ""))
    ]
    return {
        "matching": matching,
        "questions": questions,
        "long_tail": long_tail,
        "related": related,
    }


def _public_keyword(record: dict[str, Any]) -> dict[str, Any]:
    metrics = record.get("metrics") or {}
    intent = record.get("intent") or {}
    cluster = record.get("cluster") or {}
    topic = record.get("parent_topic") or {}
    search_volume = stored_metric(record, "search_volume")
    cpc = stored_metric(record, "cpc")
    clicks = stored_metric(record, "clicks")
    traffic_potential = stored_metric(record, "traffic_potential")
    return {
        "id": record.get("id"),
        "keyword": record.get("keyword"),
        "normalized_keyword": record.get("normalized_keyword"),
        "market": record.get("market"),
        "language": record.get("language"),
        "source": record.get("source"),
        "search_volume": search_volume,
        "cpc": cpc,
        "clicks": clicks,
        "traffic_potential": traffic_potential,
        "volume_status": metrics.get("volume_status") or ("available" if search_volume is not None else "unavailable"),
        "cpc_status": metrics.get("cpc_status") or ("available" if cpc is not None else "unavailable"),
        "clicks_status": "available" if clicks is not None else "unavailable",
        "traffic_potential_status": "available" if traffic_potential is not None else "unavailable",
        "serp_status": "unavailable",
        "difficulty": None if metrics.get("difficulty") is None else float(metrics.get("difficulty")),
        "difficulty_status": metrics.get("difficulty_status")
        or (
            "available"
            if metrics.get("difficulty") is not None
            and str(metrics.get("difficulty_method") or "").startswith("dataforseo")
            else "estimated"
            if metrics.get("difficulty") is not None
            else "unavailable"
        ),
        "difficulty_method": metrics.get("difficulty_method"),
        "intent_explanation": intent.get("explanation")
        or classify_intent(str(record.get("keyword") or "")).get("explanation"),
        "difficulty_calculated_at": metrics.get("calculated_at"),
        "intent": intent.get("intent"),
        "intent_confidence": intent.get("confidence"),
        "intent_method": intent.get("method"),
        "intent_calculated_at": intent.get("calculated_at"),
        "cluster_id": cluster.get("id"),
        "cluster_label": cluster.get("label"),
        "parent_topic": topic.get("topic"),
        "sources": record.get("sources") or [],
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
        "disclaimer": METRIC_DISCLAIMER,
    }


class KeywordsExplorerService:
    """Coordinate discovery, scoring, clustering, and keyword management."""

    def __init__(self) -> None:
        self.adapter = get_crawler_adapter()
        self._ready = False
        self._dataforseo_imported: set[str] = set()

    @property
    def repo(self):
        return get_keyword_repository()

    async def _ensure_ready(self) -> None:
        if self._ready:
            return
        repo = self.repo
        if hasattr(repo, "tables_ready"):
            ready = await repo.tables_ready()
            if not ready:
                raise KeywordRepositoryError(
                    "Keywords Explorer tables are missing. Apply database/features/keywords_explorer.sql."
                )
        self._ready = True

    async def _persist_keyword(
        self,
        item: dict[str, Any],
        *,
        market: str,
        language: str,
        source: str,
        pages_by_id: dict[str, dict[str, Any]],
        links: list[dict[str, Any]],
        links_by_target: dict[str, list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        source_pages = [page for page in (item.get("source_pages") or []) if page.get("page_id")]
        keyword_value = item.get("keyword") or item.get("normalized_keyword")
        page_texts = []
        source_page_records = []
        for source_row in source_pages:
            page = pages_by_id.get(str(source_row.get("page_id")))
            if page:
                source_page_records.append(page)
                page_texts.append(
                    " ".join(
                        [
                            page.get("title") or "",
                            page.get("meta_description") or "",
                            " ".join(
                                heading
                                for values in (page.get("headings") or {}).values()
                                for heading in values
                            ),
                        ]
                    )
                )
        if not page_texts:
            for page in pages_by_id.values():
                title_blob = " ".join([page.get("title") or "", page.get("meta_description") or ""]).strip()
                if title_blob:
                    page_texts.append(title_blob)
        intent = classify_intent(str(keyword_value), page_texts)
        difficulty_pages = source_page_records or list(pages_by_id.values())
        difficulty = calculate_difficulty(
            str(keyword_value),
            difficulty_pages,
            links,
            links_by_target=links_by_target if links_by_target is not None else index_links_by_target(links),
        )
        metrics_payload = {
            **difficulty,
            "difficulty_signals": difficulty.get("signals") or {},
        }
        if hasattr(self.repo, "save_analysis"):
            saved = await self.repo.save_analysis(
                keyword=str(keyword_value),
                normalized_keyword=item["normalized_keyword"],
                market=market,
                language=language,
                source=source,
                sources=source_pages,
                intent=intent,
                metrics=metrics_payload,
            )
            public = _public_keyword(saved)
            public["intent_explanation"] = intent.get("explanation")
            public["difficulty_status"] = difficulty.get("difficulty_status") or public.get("difficulty_status")
            return public
        saved = await self.repo.upsert_keyword(
            keyword=keyword_value,
            normalized_keyword=item["normalized_keyword"],
            market=market,
            language=language,
            source=source,
        )
        for source_page in source_pages:
            await self.repo.upsert_source(
                saved["id"],
                page_id=source_page.get("page_id"),
                url_id=source_page.get("url_id"),
                domain_id=source_page.get("domain_id"),
                source_url=source_page.get("url"),
                source_field=source_page.get("source_field"),
                occurrence_count=source_page.get("occurrence_count") or 1,
                weight=source_page.get("weight") or 1,
            )
        sources = await self.repo.list_sources(saved["id"])
        await self.repo.upsert_intent(
            saved["id"],
            intent=intent["intent"],
            confidence=intent["confidence"],
            method=intent["method"],
            calculated_at=intent["calculated_at"],
        )
        await self.repo.upsert_metrics(
            saved["id"],
            difficulty=difficulty["difficulty"],
            difficulty_method=difficulty["difficulty_method"],
            difficulty_signals=difficulty["signals"],
            calculated_at=difficulty["calculated_at"],
        )
        if hasattr(self.repo, "hydrate_keyword"):
            hydrated = await self.repo.hydrate_keyword(saved["id"])
            if hydrated:
                return _public_keyword(hydrated)
        return _public_keyword({**saved, "sources": sources, "intent": intent, "metrics": difficulty})

    async def discover_domain(
        self,
        domain: str,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        limit: int = 50,
        intent: str | None = None,
        min_difficulty: float | None = None,
        max_difficulty: float | None = None,
        min_volume: float | None = None,
        max_volume: float | None = None,
        min_cpc: float | None = None,
        max_cpc: float | None = None,
        treat_null_as_zero: bool = False,
        sort: str = "-relevance",
    ) -> dict[str, Any]:
        await self._ensure_ready()
        parsed = parse_domain_input(domain)
        if not parsed:
            raise KeywordsExplorerError("Invalid domain")
        validate_metric_ranges(
            min_difficulty=min_difficulty,
            max_difficulty=max_difficulty,
            min_volume=min_volume,
            max_volume=max_volume,
            min_cpc=min_cpc,
            max_cpc=max_cpc,
        )
        hostname = str(parsed["hostname"])
        path = str(parsed.get("path") or "")
        include_subdomains = bool(parsed.get("include_subdomains"))
        inspection = await self.adapter.inspect_domain(
            hostname,
            include_subdomains=include_subdomains,
            path=path,
        )
        domain_pages, links = await asyncio.gather(
            self.adapter.pages_for_domain(
                hostname,
                include_subdomains=include_subdomains,
                path="",
            ),
            self.adapter.list_links(),
        )
        path_pages = [page for page in domain_pages if _page_matches_path(page, path)] if path else domain_pages
        path_fallback = bool(path and domain_pages and not path_pages)
        pages = path_pages if path_pages else domain_pages
        crawl_info = None
        pipeline = ["searched_index"]
        if not pages and auto_crawl_enabled():
            crawl_info = await crawl_for_keyword(hostname, domain_url=str(parsed["start_url"]))
            self.adapter = get_crawler_adapter()
            pipeline.append("crawled")
            inspection = await self.adapter.inspect_domain(
                hostname,
                include_subdomains=include_subdomains,
                path=path,
            )
            domain_pages, links = await asyncio.gather(
                self.adapter.pages_for_domain(
                    hostname,
                    include_subdomains=include_subdomains,
                    path="",
                ),
                self.adapter.list_links(),
            )
            path_pages = [page for page in domain_pages if _page_matches_path(page, path)] if path else domain_pages
            path_fallback = bool(path and domain_pages and not path_pages)
            pages = path_pages if path_pages else domain_pages
        if not pages:
            message = _domain_diagnostic_message(parsed, inspection)
            if crawl_info:
                message = f"{message} {crawl_info.get('message') or ''}".strip()
            payload = {
                "status": "no_crawler_data",
                "domain": hostname,
                "root_domain": parsed["root_domain"],
                "start_url": parsed["start_url"],
                "path": path or "/",
                "crawler_data_available": False,
                "crawler_inspection": inspection,
                "crawl": crawl_info,
                "pipeline": pipeline,
                "message": message,
                "pages_examined": 0,
                "keywords": [],
                "search_volume": None,
                "cpc": None,
                "disclaimer": METRIC_DISCLAIMER,
            }
            await self.repo.add_history("discover_domain", {"domain": domain}, payload)
            return payload
        extracted = filter_verified_keywords(discover_keywords_from_pages(pages), pages)
        pipeline.append("verified")
        pages_by_id = {str(page.get("page_id")): page for page in pages}
        links_by_target = index_links_by_target(links)
        saved = []
        for item in extracted[: max(limit, 50)]:
            persisted = await self._persist_keyword(
                item,
                market=market,
                language=language,
                source="domain_discovery",
                pages_by_id=pages_by_id,
                links=links,
                links_by_target=links_by_target,
            )
            saved.append(
                {
                    **persisted,
                    "relevance_score": item.get("score"),
                    "source_kind": "crawler_extracted",
                }
            )
        metric_filters = {
            "min_difficulty": min_difficulty,
            "max_difficulty": max_difficulty,
            "min_volume": min_volume,
            "max_volume": max_volume,
            "min_cpc": min_cpc,
            "max_cpc": max_cpc,
            "treat_null_as_zero": treat_null_as_zero,
        }
        filtered = [
            item
            for item in saved
            if matches_metric_filters(item, metric_filters) and (not intent or item.get("intent") == intent)
        ]
        ranked = await self._enrich_keyword_metrics(sort_keyword_rows(filtered, sort)[:limit])
        internal_urls = []
        seen_urls: set[str] = set()
        page_urls = {str(page.get("url") or "") for page in pages}
        for link in links:
            source = str(link.get("source_url") or "")
            target = str(link.get("target_url") or "")
            if source in page_urls and target and target not in seen_urls:
                seen_urls.add(target)
                internal_urls.append({"source_url": source, "target_url": target})
            if len(internal_urls) >= 50:
                break
        page_keywords = []
        for page in pages[:25]:
            page_terms = []
            seen_terms: set[str] = set()
            for item in extract_from_page(page):
                key = item.get("normalized_keyword")
                if not key or key in seen_terms:
                    continue
                seen_terms.add(key)
                page_terms.append(key)
                if len(page_terms) >= 8:
                    break
            page_keywords.append(
                {
                    "url": page.get("url"),
                    "title": page.get("title"),
                    "keywords": page_terms,
                }
            )
        note = None
        if path_fallback:
            note = (
                f"Indexed pages exist for {hostname}, but none match the requested path {path}. "
                f"Discovery used {len(pages)} indexed pages for this domain instead of starting a new crawl."
            )
        result = {
            "status": "ok",
            "domain": hostname,
            "root_domain": parsed["root_domain"],
            "start_url": parsed["start_url"],
            "path": path or "/",
            "crawler_data_available": True,
            "crawler_inspection": inspection,
            "pages_examined": len(pages),
            "internal_urls": internal_urls,
            "page_keywords": page_keywords,
            "keywords": ranked,
            "count": len(ranked),
            "search_volume": None,
            "cpc": None,
            "message": note,
            "crawl": crawl_info,
            "pipeline": pipeline,
            "verified": True,
            "disclaimer": METRIC_DISCLAIMER,
        }
        await self.repo.add_history(
            "discover_domain",
            {"domain": hostname, "market": market},
            {"count": result["count"], "pages_examined": len(pages)},
        )
        return result

    async def discover_seed(
        self,
        keyword: str,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        limit: int = 50,
        domain: str | None = None,
        allow_crawl: bool = True,
    ) -> dict[str, Any]:
        await self._ensure_ready()
        normalized = normalize_keyword(keyword)
        if not normalized:
            raise KeywordsExplorerError("Invalid seed keyword")
        pages, all_pages, links = await asyncio.gather(
            self.adapter.pages_matching_seed(normalized),
            self.adapter.load_pages(),
            self.adapter.list_links(),
        )
        domain_inspection = None
        crawl_info = None
        pipeline = ["searched_index"]
        parsed = None
        if domain:
            parsed = parse_domain_input(domain)
            if not parsed:
                raise KeywordsExplorerError("Invalid domain")
            hostname = str(parsed["hostname"])
            include_subdomains = bool(parsed.get("include_subdomains"))
            domain_inspection = await self.adapter.inspect_domain(
                hostname,
                include_subdomains=include_subdomains,
                path=str(parsed.get("path") or ""),
            )
            domain_pages = await self.adapter.pages_for_domain(
                hostname,
                include_subdomains=include_subdomains,
                path="",
            )
            if not domain_pages and allow_crawl and auto_crawl_enabled():
                crawl_info = await crawl_for_keyword(normalized, domain_url=str(parsed["start_url"]))
                self.adapter = get_crawler_adapter()
                pipeline.append("crawled")
                pages, all_pages, links = await asyncio.gather(
                    self.adapter.pages_matching_seed(normalized),
                    self.adapter.load_pages(),
                    self.adapter.list_links(),
                )
                domain_inspection = await self.adapter.inspect_domain(
                    hostname,
                    include_subdomains=include_subdomains,
                    path=str(parsed.get("path") or ""),
                )
                domain_pages = await self.adapter.pages_for_domain(
                    hostname,
                    include_subdomains=include_subdomains,
                    path="",
                )
            if not domain_pages:
                seed_record = await self._persist_keyword(
                    {
                        "keyword": keyword.strip(),
                        "normalized_keyword": normalized,
                        "source_pages": [],
                    },
                    market=market,
                    language=language,
                    source="seed_discovery",
                    pages_by_id={str(page.get("page_id")): page for page in all_pages},
                    links=links,
                    links_by_target=index_links_by_target(links),
                )
                seed_row = {**seed_record, "source_kind": "user_seed", "relevance_score": 100}
                message = _domain_diagnostic_message(parsed, domain_inspection)
                if crawl_info:
                    message = f"{message} {crawl_info.get('message') or ''}".strip()
                seed_row = (await self._enrich_keyword_metrics([seed_row]))[0]
                payload = {
                    "status": "no_crawler_data",
                    "seed": normalized,
                    "domain": hostname,
                    "seed_keyword": seed_row,
                    "crawler_data_available": False,
                    "crawler_inspection": domain_inspection,
                    "pages_indexed": len(all_pages),
                    "pages_matched": 0,
                    "crawl": crawl_info,
                    "pipeline": pipeline,
                    "message": message,
                    "suggestions": [seed_row],
                    "discovered_keywords": [seed_row],
                    "generated_suggestions": [],
                    "matching": [seed_row],
                    "questions": [],
                    "long_tail": [],
                    "related": [],
                    "suggestion_source": "indexed_crawler_content",
                    "disclaimer": METRIC_DISCLAIMER,
                }
                await self.repo.add_history("discover_seed", {"keyword": keyword, "domain": domain}, payload)
                return payload
            domain_ids = {str(page.get("page_id")) for page in domain_pages}
            pages = [page for page in pages if str(page.get("page_id")) in domain_ids]
        if not pages and allow_crawl and auto_crawl_enabled():
            crawl_info = await crawl_for_keyword(
                normalized,
                domain_url=str(parsed["start_url"]) if parsed else None,
            )
            self.adapter = get_crawler_adapter()
            pipeline.append("crawled")
            pages, all_pages, links = await asyncio.gather(
                self.adapter.pages_matching_seed(normalized),
                self.adapter.load_pages(),
                self.adapter.list_links(),
            )
            if domain and parsed:
                domain_pages = await self.adapter.pages_for_domain(
                    str(parsed["hostname"]),
                    include_subdomains=bool(parsed.get("include_subdomains")),
                    path="",
                )
                domain_ids = {str(page.get("page_id")) for page in domain_pages}
                pages = [page for page in pages if str(page.get("page_id")) in domain_ids]
        pages_by_id = {
            str(page.get("page_id")): page
            for page in (pages or all_pages)
        }
        links_by_target = index_links_by_target(links)
        seed_record = await self._persist_keyword(
            {
                "keyword": keyword.strip(),
                "normalized_keyword": normalized,
                "source_pages": [
                    {
                        "page_id": page.get("page_id"),
                        "url_id": page.get("url_id"),
                        "domain_id": page.get("domain_id"),
                        "url": page.get("url"),
                        "source_field": "seed",
                        "occurrence_count": 1,
                        "weight": 1,
                    }
                    for page in pages
                ],
            },
            market=market,
            language=language,
            source="seed_discovery",
            pages_by_id=pages_by_id,
            links=links,
            links_by_target=links_by_target,
        )
        if not pages:
            indexed = len(all_pages)
            hosts = sorted({str(page.get("hostname") or "") for page in all_pages if page.get("hostname")})
            host_note = f" Indexed domains: {', '.join(hosts)}." if hosts else ""
            if indexed:
                message = (
                    "No indexed crawler pages matched this seed keyword. "
                    f"Read {indexed} indexed crawler pages.{host_note} "
                    "The seed was saved and scored from available signals. "
                    "Suggestions are generated only from existing crawled content."
                )
            else:
                message = (
                    "No indexed crawler pages matched this seed keyword. "
                    "The seed was saved. Suggestions are generated only from existing crawled content."
                )
            if domain:
                message = (
                    f"No indexed pages for {domain} matched this seed keyword. "
                    + message
                )
            if crawl_info:
                message = f"{message} {crawl_info.get('message') or ''}".strip()
            seed_row = {**seed_record, "source_kind": "user_seed", "relevance_score": 100}
            seed_row = (await self._enrich_keyword_metrics([seed_row]))[0]
            payload = {
                "status": "no_crawler_data",
                "seed": normalized,
                "domain": domain,
                "seed_keyword": seed_row,
                "crawler_data_available": False,
                "crawler_inspection": domain_inspection,
                "pages_indexed": indexed,
                "pages_matched": 0,
                "indexed_hosts": hosts,
                "crawl": crawl_info,
                "pipeline": pipeline,
                "message": message,
                "suggestions": [seed_row],
                "discovered_keywords": [seed_row],
                "generated_suggestions": [],
                "matching": [seed_row],
                "questions": [],
                "long_tail": [],
                "related": [],
                "suggestion_source": "indexed_crawler_content",
                "disclaimer": (
                    "These are not Google keyword suggestions. "
                    + METRIC_DISCLAIMER
                ),
            }
            await self.repo.add_history("discover_seed", {"keyword": keyword}, payload)
            return payload
        suggestions = filter_verified_keywords(generate_suggestions(normalized, pages, limit=limit), pages)
        pipeline.append("verified")
        seen_suggestions = {item["normalized_keyword"] for item in suggestions}
        for item in discover_keywords_from_pages(pages):
            candidate = item.get("normalized_keyword")
            if not candidate or candidate == normalized or candidate in seen_suggestions:
                continue
            if not (
                seed_keyword_matches(normalized, candidate)
                or seed_tokens_match(normalized, candidate)
                or phrase_matches(normalized, candidate)
            ):
                continue
            seen_suggestions.add(candidate)
            suggestions.append(
                {
                    "keyword": item.get("keyword") or candidate,
                    "normalized_keyword": candidate,
                    "relevance_score": item.get("score") or 0,
                    "score_method": item.get("method"),
                    "score_label": "internally_calculated_relevance",
                    "source_pages": item.get("source_pages") or [],
                    "occurrence_count": item.get("occurrence_count"),
                }
            )
        for item in extract_question_phrases(pages, seed=normalized, limit=limit):
            candidate = item.get("normalized_keyword")
            if not candidate or candidate in seen_suggestions:
                continue
            seen_suggestions.add(candidate)
            suggestions.append(item)
        suggestions = filter_verified_keywords(suggestions, pages)
        saved_suggestions = []
        for item in suggestions[: max(limit, 50)]:
            persisted = await self._persist_keyword(
                {
                    "keyword": item["keyword"],
                    "normalized_keyword": item["normalized_keyword"],
                    "source_pages": item.get("source_pages") or [],
                },
                market=market,
                language=language,
                source="seed_discovery",
                pages_by_id=pages_by_id,
                links=links,
                links_by_target=links_by_target,
            )
            await self.repo.upsert_suggestion(
                seed_keyword=keyword,
                normalized_seed=normalized,
                suggested_keyword_id=persisted["id"],
                relevance_score=item.get("relevance_score") or 0,
                method=item.get("score_method") or "internal_ngram_cooccurrence_v1",
                market=market,
            )
            saved_suggestions.append(
                {
                    **persisted,
                    **item,
                    "id": persisted["id"],
                    "source_kind": "crawler_extracted",
                }
            )
        discovered_keywords = await self._enrich_keyword_metrics(
            saved_suggestions or [{**seed_record, "source_kind": "user_seed", "relevance_score": 100}]
        )
        saved_suggestions = discovered_keywords if saved_suggestions else saved_suggestions
        message = None
        if not saved_suggestions:
            message = (
                f"Matched {len(pages)} indexed crawler page(s) for this seed, "
                "but no additional topical keywords could be extracted from the page content. "
                "The seed keyword is shown from existing crawler data."
            )
        result = {
            "status": "ok",
            "seed": normalized,
            "domain": domain,
            "seed_keyword": {**seed_record, "source_kind": "user_seed"},
            "crawler_data_available": True,
            "crawler_inspection": domain_inspection,
            "pages_indexed": len(all_pages),
            "pages_examined": len(pages),
            "pages_matched": len(pages),
            "crawl": crawl_info,
            "pipeline": pipeline,
            "verified": True,
            "suggestions": saved_suggestions or discovered_keywords,
            "discovered_keywords": discovered_keywords,
            "generated_suggestions": [],
            "suggestion_source": "indexed_crawler_content",
            "message": message,
            **categorize_seed_keywords(normalized, discovered_keywords),
            "count": len(discovered_keywords),
            "score_label": "internally_calculated_relevance",
            "disclaimer": (
                "Suggestions are generated from indexed crawler content, not Google autocomplete. "
                + METRIC_DISCLAIMER
            ),
        }
        await self.repo.add_history(
            "discover_seed",
            {"keyword": normalized, "market": market},
            {"count": result["count"], "pages_examined": len(pages)},
        )
        return result

    async def crawler_keywords_for_seed(
        self,
        keyword: str,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        limit: int = 50,
        include_extracted: bool = False,
        allow_crawl: bool = True,
    ) -> dict[str, Any]:
        """Persist and return crawler-derived keywords for a seed phrase."""
        discovery = await self.discover_seed(
            keyword,
            market=market,
            language=language,
            limit=limit,
            allow_crawl=allow_crawl,
        )
        extracted_saved: list[dict[str, Any]] = []
        if include_extracted and discovery.get("status") == "ok":
            normalized = normalize_keyword(keyword)
            pages = await self.adapter.pages_matching_seed(normalized) if normalized else []
            if pages:
                all_pages, links = await asyncio.gather(self.adapter.load_pages(), self.adapter.list_links())
                pages_by_id = {str(page.get("page_id")): page for page in all_pages}
                links_by_target = index_links_by_target(links)
                for item in discover_keywords_from_pages(pages)[: max(limit, 50)]:
                    extracted_saved.append(
                        await self._persist_keyword(
                            item,
                            market=market,
                            language=language,
                            source="seed_discovery",
                            pages_by_id=pages_by_id,
                            links=links,
                            links_by_target=links_by_target,
                        )
                    )
        corpus: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in [*(discovery.get("suggestions") or []), *extracted_saved]:
            key = str(item.get("normalized_keyword") or item.get("id") or "")
            if not key or key in seen:
                continue
            seen.add(key)
            corpus.append(item)
        return {**discovery, "corpus": corpus}

    async def save_keyword(
        self,
        keyword: str,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        source: str = "manual",
    ) -> dict[str, Any]:
        await self._ensure_ready()
        normalized = normalize_keyword(keyword)
        if not normalized:
            raise KeywordsExplorerError("Invalid keyword")
        pages, links = await asyncio.gather(self.adapter.load_pages(), self.adapter.list_links())
        pages_by_id = {str(page.get("page_id")): page for page in pages}
        return await self._persist_keyword(
            {"keyword": keyword.strip(), "normalized_keyword": normalized, "source_pages": []},
            market=market,
            language=language,
            source=source,
            pages_by_id=pages_by_id,
            links=links,
            links_by_target=index_links_by_target(links),
        )

    async def list_keywords(self, **filters: Any) -> dict[str, Any]:
        await self._ensure_ready()
        validate_metric_ranges(
            min_difficulty=filters.get("min_difficulty"),
            max_difficulty=filters.get("max_difficulty"),
            min_volume=filters.get("min_volume"),
            max_volume=filters.get("max_volume"),
            min_cpc=filters.get("min_cpc"),
            max_cpc=filters.get("max_cpc"),
        )
        sort = str(filters.get("sort") or "keyword")
        repo_filters = {**filters, "limit": 10000, "offset": 0}
        rows, total = await self.repo.list_keywords(**repo_filters)
        public_rows = sort_keyword_rows([_public_keyword(row) for row in rows], sort)
        limit = int(filters.get("limit") or 50)
        offset = int(filters.get("offset") or 0)
        page = await self._enrich_keyword_metrics(public_rows[offset : offset + limit])
        return {
            "items": page,
            "total": total,
            "limit": limit,
            "offset": offset,
            "sort": sort,
            "device": filters.get("device"),
            "device_metrics": "unavailable",
            "disclaimer": (
                "Device-specific demand metrics stay unavailable without a measurement source. "
                + METRIC_DISCLAIMER
                if filters.get("device")
                else METRIC_DISCLAIMER
            ),
        }

    async def refresh_saved_keywords(
        self,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
    ) -> dict[str, Any]:
        """Recalculate crawler-supported metrics for saved keywords without inventing demand data."""
        await self._ensure_ready()
        pages, links = await asyncio.gather(self.adapter.load_pages(), self.adapter.list_links())
        pages_by_id = {str(page.get("page_id")): page for page in pages}
        links_by_target = index_links_by_target(links)
        saved = await self.repo.list_all_keywords(market, language)
        refreshed = []
        for record in saved:
            previous_metrics = record.get("metrics") or {}
            previous_intent = record.get("intent") or {}
            sources = record.get("sources") or await self.repo.list_sources(record["id"])
            persisted = await self._persist_keyword(
                {
                    "keyword": record.get("keyword"),
                    "normalized_keyword": record.get("normalized_keyword"),
                    "source_pages": sources,
                },
                market=market,
                language=language,
                source=record.get("source") or "manual",
                pages_by_id=pages_by_id,
                links=links,
                links_by_target=links_by_target,
            )
            if str(previous_metrics.get("difficulty_method") or "").startswith("dataforseo") and previous_metrics.get("difficulty") is not None:
                await self.repo.upsert_metrics(
                    persisted["id"],
                    difficulty=previous_metrics.get("difficulty"),
                    difficulty_method=previous_metrics.get("difficulty_method"),
                    difficulty_signals=previous_metrics.get("difficulty_signals") or {},
                    calculated_at=previous_metrics.get("calculated_at"),
                )
                persisted["difficulty"] = float(previous_metrics["difficulty"])
                persisted["difficulty_status"] = "available"
                persisted["difficulty_method"] = previous_metrics.get("difficulty_method")
            elif persisted.get("difficulty") is None and previous_metrics.get("difficulty") is not None:
                await self.repo.upsert_metrics(
                    persisted["id"],
                    difficulty=previous_metrics.get("difficulty"),
                    difficulty_method=previous_metrics.get("difficulty_method"),
                    difficulty_signals=previous_metrics.get("difficulty_signals") or {},
                    calculated_at=previous_metrics.get("calculated_at"),
                )
                persisted["difficulty"] = float(previous_metrics["difficulty"])
                persisted["difficulty_status"] = previous_metrics.get("difficulty_status") or "estimated"
            if not persisted.get("intent") and previous_intent.get("intent"):
                await self.repo.upsert_intent(
                    persisted["id"],
                    intent=previous_intent.get("intent"),
                    confidence=previous_intent.get("confidence"),
                    method=previous_intent.get("method"),
                    calculated_at=previous_intent.get("calculated_at"),
                )
                persisted["intent"] = previous_intent.get("intent")
            if hasattr(self.repo, "hydrate_keyword"):
                hydrated = await self.repo.hydrate_keyword(persisted["id"])
                if hydrated:
                    public = _public_keyword(hydrated)
                    persisted = {**persisted, **public}
            if persisted.get("search_volume") is None and record.get("search_volume") is not None:
                persisted["search_volume"] = record.get("search_volume")
            if persisted.get("cpc") is None and record.get("cpc") is not None:
                persisted["cpc"] = record.get("cpc")
            refreshed.append(persisted)
        return {
            "status": "ok",
            "market": market,
            "language": language,
            "count": len(refreshed),
            "items": refreshed,
            "search_volume": None,
            "cpc": None,
            "disclaimer": (
                "Refresh updates internal intent and KD from indexed crawler signals. "
                "Stored search volume, CPC, clicks, and SERP values are preserved. "
                + METRIC_DISCLAIMER
            ),
        }

    async def refresh_volume_metrics(
        self,
        keyword_ids: list[str] | None = None,
        *,
        limit: int = 100,
    ) -> dict[str, Any]:
        await self._ensure_ready()
        if not google_ads_configured():
            return {
                "status": "unavailable",
                "provider": "google_ads",
                "count": 0,
                "items": [],
                "message": (
                    "Google Ads credentials are missing. Search volume and CPC stay "
                    "unavailable and are not invented. "
                    f"Add {', '.join(google_ads_missing_fields())} in backend/.env."
                ),
                "disclaimer": METRIC_DISCLAIMER,
            }
        if keyword_ids:
            records = []
            for keyword_id in keyword_ids:
                record = await self.repo.get_keyword(keyword_id)
                if record:
                    records.append(record)
        else:
            rows = await self.repo.list_all_keywords(DEFAULT_MARKET, DEFAULT_LANGUAGE)
            records = [row for row in rows if row.get("search_volume") is None][:limit]
        if not records:
            return {
                "status": "ok",
                "provider": "google_ads",
                "count": 0,
                "items": [],
                "message": "No keywords need volume metrics.",
                "disclaimer": METRIC_DISCLAIMER,
            }
        try:
            lookup = await keyword_metrics_lookup([record["keyword"] for record in records])
        except GoogleAdsApiError as exc:
            raise KeywordsExplorerError(str(exc)) from exc
        if lookup.get("status") != "available":
            raise KeywordsExplorerError(lookup.get("message") or "Google Ads lookup failed")
        by_normalized = index_keyword_metrics(lookup["items"])
        refreshed: list[dict[str, Any]] = []
        for record in records:
            item = by_normalized.get(normalize_keyword(record["keyword"]))
            if not item or (item.get("search_volume") is None and item.get("cpc") is None):
                continue
            await self.repo.upsert_volume_metrics(
                record["id"],
                search_volume=item.get("search_volume"),
                cpc=item.get("cpc"),
                volume_status="available",
                cpc_status="available" if item.get("cpc") is not None else "unavailable",
            )
            merged = {
                **record,
                "search_volume": item.get("search_volume"),
                "cpc": item.get("cpc"),
                "volume_status": "available",
                "cpc_status": "available" if item.get("cpc") is not None else "unavailable",
            }
            if hasattr(self.repo, "hydrate_keyword"):
                hydrated = await self.repo.hydrate_keyword(record["id"])
                if hydrated:
                    merged = hydrated
            refreshed.append(_public_keyword(merged))
        return {
            "status": "ok",
            "provider": "google_ads",
            "count": len(refreshed),
            "items": refreshed,
            "message": f"Fetched measured volume/CPC for {len(refreshed)} keywords from Google Ads Keyword Planner.",
            "disclaimer": (
                "Search volume and CPC are measured by Google Ads Keyword Planner. "
                "They are not internal estimates."
            ),
        }

    async def refresh_volume_metrics_dataforseo(
        self,
        keyword_ids: list[str] | None = None,
        *,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Extra path: fill volume/CPC from DataForSEO without using Google Ads endpoints."""
        await self._ensure_ready()
        if not dataforseo_configured():
            return {
                "status": "unavailable",
                "provider": "dataforseo",
                "count": 0,
                "items": [],
                "message": (
                    "DataForSEO credentials are missing. Search volume and CPC stay unavailable "
                    "and are not invented. "
                    f"Add {', '.join(dataforseo_missing_fields())} in backend/.env."
                ),
                "disclaimer": METRIC_DISCLAIMER,
            }
        if keyword_ids:
            records = []
            for keyword_id in keyword_ids:
                record = await self.repo.get_keyword(keyword_id)
                if record:
                    records.append(record)
        else:
            rows = await self.repo.list_all_keywords(DEFAULT_MARKET, DEFAULT_LANGUAGE)
            records = [row for row in rows if row.get("search_volume") is None][:limit]
        if not records:
            return {
                "status": "ok",
                "provider": "dataforseo",
                "count": 0,
                "items": [],
                "message": "No keywords need volume metrics.",
                "disclaimer": METRIC_DISCLAIMER,
            }
        try:
            lookup = await dataforseo_keyword_metrics_lookup([record["keyword"] for record in records])
        except DataForSeoApiError as exc:
            raise KeywordsExplorerError(str(exc)) from exc
        if lookup.get("status") != "available":
            return {
                "status": lookup.get("status") or "unavailable",
                "provider": "dataforseo",
                "count": 0,
                "items": [],
                "message": lookup.get("message") or "DataForSEO lookup failed",
                "disclaimer": lookup.get("disclaimer") or METRIC_DISCLAIMER,
            }
        by_normalized = index_dataforseo_keyword_metrics(lookup.get("items") or [])
        refreshed: list[dict[str, Any]] = []
        for record in records:
            item = by_normalized.get(normalize_keyword(record["keyword"]))
            if not item or (item.get("search_volume") is None and item.get("cpc") is None):
                continue
            await self.repo.upsert_volume_metrics(
                record["id"],
                search_volume=item.get("search_volume"),
                cpc=item.get("cpc"),
                volume_status="available",
                cpc_status="available" if item.get("cpc") is not None else "unavailable",
            )
            merged = {
                **record,
                "search_volume": item.get("search_volume"),
                "cpc": item.get("cpc"),
                "volume_status": "available",
                "cpc_status": "available" if item.get("cpc") is not None else "unavailable",
            }
            if hasattr(self.repo, "hydrate_keyword"):
                hydrated = await self.repo.hydrate_keyword(record["id"])
                if hydrated:
                    merged = hydrated
            refreshed.append(_public_keyword(merged))
        return {
            "status": "ok",
            "provider": "dataforseo",
            "count": len(refreshed),
            "items": refreshed,
            "message": f"Fetched measured volume/CPC for {len(refreshed)} keywords from DataForSEO.",
            "disclaimer": (
                "Search volume and CPC come from DataForSEO Labs Keyword Overview. "
                "They are not invented here."
            ),
        }

    async def _apply_volume_item(self, row: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
        await self.repo.upsert_volume_metrics(
            row["id"],
            search_volume=item.get("search_volume"),
            cpc=item.get("cpc"),
            volume_status="available",
            cpc_status="available" if item.get("cpc") is not None else "unavailable",
        )
        merged = {
            **row,
            "search_volume": item.get("search_volume"),
            "cpc": item.get("cpc"),
            "volume_status": "available",
            "cpc_status": "available" if item.get("cpc") is not None else "unavailable",
        }
        if hasattr(self.repo, "hydrate_keyword"):
            hydrated = await self.repo.hydrate_keyword(row["id"])
            if hydrated:
                merged = {**merged, **_public_keyword(hydrated)}
        return merged

    async def _apply_difficulty_item(self, row: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
        difficulty = item.get("difficulty")
        if difficulty is None:
            return row
        await self.repo.upsert_metrics(
            row["id"],
            difficulty=difficulty,
            difficulty_method=item.get("difficulty_method") or DATAFORSEO_DIFFICULTY_METHOD,
            difficulty_signals={"source": item.get("source") or DATAFORSEO_DIFFICULTY_METHOD},
        )
        merged = {
            **row,
            "difficulty": float(difficulty),
            "difficulty_status": "available",
            "difficulty_method": item.get("difficulty_method") or DATAFORSEO_DIFFICULTY_METHOD,
        }
        if hasattr(self.repo, "hydrate_keyword"):
            hydrated = await self.repo.hydrate_keyword(row["id"])
            if hydrated:
                merged = {**merged, **_public_keyword(hydrated)}
                merged["difficulty"] = float(difficulty)
                merged["difficulty_status"] = "available"
        return merged

    async def _apply_dataforseo_difficulty(
        self,
        rows: list[dict[str, Any]],
        *,
        market: str | None = None,
        force: bool = False,
    ) -> list[dict[str, Any]]:
        if not rows or not dataforseo_configured():
            return rows
        missing = [
            row
            for row in rows
            if row.get("id")
            and (
                force
                or row.get("difficulty") is None
                or not str(row.get("difficulty_method") or "").startswith("dataforseo")
            )
        ][:1000]
        if not missing:
            return rows
        try:
            lookup = await dataforseo_keyword_difficulty_lookup(
                [str(row.get("keyword") or "") for row in missing],
                market=market,
            )
        except DataForSeoApiError:
            return rows
        if lookup.get("status") != "available":
            return rows
        by_normalized = index_dataforseo_keyword_metrics(lookup.get("items") or [])
        updated: dict[str, dict[str, Any]] = {}
        for row in missing:
            item = by_normalized.get(normalize_keyword(str(row.get("keyword") or "")))
            if not item or item.get("difficulty") is None:
                continue
            updated[str(row["id"])] = await self._apply_difficulty_item(row, item)
        return [updated.get(str(row.get("id")), row) for row in rows]

    async def import_dataforseo_keyword_ideas(
        self,
        keyword: str,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Persist DataForSEO keyword ideas with measured volume/CPC. Never invents values."""
        await self._ensure_ready()
        normalized = normalize_keyword(keyword)
        if not normalized:
            raise KeywordsExplorerError("Invalid seed keyword")
        if not dataforseo_configured():
            return {
                "status": "unavailable",
                "provider": "dataforseo",
                "seed": normalized,
                "items": [],
                "message": (
                    "DataForSEO credentials are missing. Keyword ideas, volume, and CPC stay "
                    "unavailable and are not invented. "
                    f"Add {', '.join(dataforseo_missing_fields())} in backend/.env."
                ),
                "disclaimer": METRIC_DISCLAIMER,
            }
        cache_key = f"{normalized}|{market}|{language}"
        dfs_disclaimer = (
            "Keyword ideas, search volume, CPC, and Keyword Difficulty come from DataForSEO Labs. "
            "They are not invented here."
        )
        if cache_key in self._dataforseo_imported:
            return {
                "status": "ok",
                "provider": "dataforseo",
                "seed": normalized,
                "items": [],
                "cached": True,
                "message": "Showing stored DataForSEO keyword ideas with measured volume, CPC, and KD.",
                "disclaimer": dfs_disclaimer,
            }
        try:
            lookup = await dataforseo_keyword_ideas_lookup(
                [keyword.strip()],
                limit=max(limit, 50),
                market=market,
            )
        except DataForSeoApiError as exc:
            raise KeywordsExplorerError(str(exc)) from exc
        if lookup.get("status") != "available":
            return {
                "status": lookup.get("status") or "unavailable",
                "provider": "dataforseo",
                "seed": normalized,
                "items": [],
                "message": lookup.get("message") or "DataForSEO returned no keyword ideas.",
                "disclaimer": lookup.get("disclaimer") or METRIC_DISCLAIMER,
            }
        pages, links = await asyncio.gather(self.adapter.load_pages(), self.adapter.list_links())
        pages_by_id = {str(page.get("page_id")): page for page in pages}
        links_by_target = index_links_by_target(links)
        saved: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in lookup.get("items") or []:
            phrase = str(item.get("keyword") or "").strip()
            key = normalize_keyword(phrase)
            if not phrase or not key or key in seen:
                continue
            if item.get("search_volume") is None and item.get("cpc") is None:
                continue
            seen.add(key)
            persisted = await self._persist_keyword(
                {
                    "keyword": phrase,
                    "normalized_keyword": key,
                    "source_pages": [],
                },
                market=market,
                language=language,
                source="dataforseo",
                pages_by_id=pages_by_id,
                links=links,
                links_by_target=links_by_target,
            )
            persisted = await self._apply_volume_item(persisted, item)
            saved.append(
                {
                    **persisted,
                    "source_kind": "dataforseo",
                    "relevance_score": 80 if key == normalized else 60,
                }
            )
            if len(saved) >= max(limit, 50):
                break
        saved = await self._apply_dataforseo_difficulty(saved, market=market, force=True)
        self._dataforseo_imported.add(cache_key)
        return {
            "status": "ok",
            "provider": "dataforseo",
            "seed": normalized,
            "items": saved,
            "count": len(saved),
            "message": (
                f"Fetched {len(saved)} keyword idea(s) with measured volume, CPC, "
                "and Keyword Difficulty from DataForSEO."
            ),
            "disclaimer": lookup.get("disclaimer") or dfs_disclaimer,
        }

    async def _enrich_keyword_metrics(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Fill missing volume/CPC/KD from Keyword Planner or DataForSEO. Never invents values."""
        if not rows:
            return rows
        missing = [
            row for row in rows
            if row.get("id") and stored_metric(row, "search_volume") is None
        ][:1000]
        updated_rows = rows
        if missing:
            phrases = [str(row.get("keyword") or "") for row in missing]
            by_normalized: dict[str, dict[str, Any]] = {}
            if google_ads_configured():
                try:
                    lookup = await keyword_metrics_lookup(phrases)
                except GoogleAdsApiError:
                    lookup = {}
                if lookup.get("status") == "available":
                    by_normalized = index_keyword_metrics(lookup.get("items") or [])
            if not by_normalized and dataforseo_configured():
                try:
                    lookup = await dataforseo_keyword_metrics_lookup(phrases)
                except DataForSeoApiError:
                    lookup = {}
                if lookup.get("status") == "available":
                    by_normalized = index_dataforseo_keyword_metrics(lookup.get("items") or [])
            if by_normalized:
                updated: dict[str, dict[str, Any]] = {}
                for row in missing:
                    item = by_normalized.get(normalize_keyword(str(row.get("keyword") or "")))
                    if not item or (item.get("search_volume") is None and item.get("cpc") is None):
                        continue
                    updated[str(row["id"])] = await self._apply_volume_item(row, item)
                updated_rows = [updated.get(str(row.get("id")), row) for row in rows]
        market = next((str(row.get("market")) for row in updated_rows if row.get("market")), None)
        return await self._apply_dataforseo_difficulty(updated_rows, market=market)

    async def get_keyword(self, keyword_id: str) -> dict[str, Any] | None:
        await self._ensure_ready()
        match = None
        if hasattr(self.repo, "hydrate_keyword"):
            match = await self.repo.hydrate_keyword(keyword_id)
        if not match:
            record = await self.repo.get_keyword(keyword_id)
            if not record:
                return None
            match = {**record, "sources": await self.repo.list_sources(keyword_id)}
        public = _public_keyword(match)
        public["source_pages"] = public.get("sources") or []
        enriched = await self._enrich_keyword_metrics([public])
        return enriched[0]

    async def related(self, keyword_id: str, limit: int = 20) -> dict[str, Any] | None:
        detail = await self.get_keyword(keyword_id)
        if not detail:
            return None
        record = await self.repo.get_keyword(keyword_id)
        assert record is not None
        candidates = await self.repo.list_all_keywords(
            record.get("market") or DEFAULT_MARKET,
            record.get("language") or DEFAULT_LANGUAGE,
        )
        target = {
            **record,
            "sources": detail.get("sources") or [],
            "page_ids": _page_ids_from_sources(detail.get("sources") or []),
            "intent": detail.get("intent"),
            "cluster_id": detail.get("cluster_id"),
        }
        prepared = []
        for candidate in candidates:
            prepared.append(
                {
                    **candidate,
                    "page_ids": _page_ids_from_sources(candidate.get("sources") or []),
                    "intent": candidate.get("intent", {}).get("intent")
                    if isinstance(candidate.get("intent"), dict)
                    else candidate.get("intent"),
                    "cluster_id": (candidate.get("cluster") or {}).get("id"),
                }
            )
        related = find_related_keywords(target, prepared, limit=limit)
        return {
            "keyword_id": keyword_id,
            "keyword": detail.get("keyword"),
            "related": related,
            "count": len(related),
            "score_label": "internally_calculated_relatedness",
        }

    async def difficulty(self, keyword_id: str) -> dict[str, Any] | None:
        record = await self.repo.get_keyword(keyword_id)
        if not record:
            return None
        pages, links = await asyncio.gather(self.adapter.load_pages(), self.adapter.list_links())
        result = calculate_difficulty(
            record["keyword"],
            pages,
            links,
            links_by_target=index_links_by_target(links),
        )
        await self.repo.upsert_metrics(
            keyword_id,
            difficulty=result["difficulty"],
            difficulty_method=result["difficulty_method"],
            difficulty_signals=result["signals"],
            calculated_at=result["calculated_at"],
        )
        return {"keyword_id": keyword_id, **result}

    async def delete_keyword(self, keyword_id: str) -> bool:
        await self._ensure_ready()
        before = await self.adapter.crawler_snapshot_ids()
        deleted = await self.repo.delete_keyword(keyword_id)
        after = await self.adapter.crawler_snapshot_ids()
        if before != after:
            raise KeywordRepositoryError("Crawler records changed during keyword deletion")
        if deleted:
            await self.repo.add_history("delete_keyword", {"keyword_id": keyword_id}, {"deleted": True})
        return deleted

    async def run_clustering(
        self,
        *,
        market: str = DEFAULT_MARKET,
        language: str = DEFAULT_LANGUAGE,
        threshold: float | None = None,
    ) -> dict[str, Any]:
        await self._ensure_ready()
        keywords = await self.repo.list_all_keywords(market, language)
        prepared = []
        for item in keywords:
            prepared.append(
                {
                    **item,
                    "page_ids": _page_ids_from_sources(item.get("sources") or []),
                    "intent": (item.get("intent") or {}).get("intent")
                    if isinstance(item.get("intent"), dict)
                    else item.get("intent"),
                    "score": (item.get("metrics") or {}).get("difficulty") or 0,
                }
            )
        clusters = cluster_keywords(prepared, threshold=threshold)
        topics = generate_parent_topics(clusters)
        stored = await self.repo.replace_clusters(market, clusters, topics)
        result = {
            "status": "ok",
            "market": market,
            "threshold": clusters[0]["threshold"] if clusters else threshold,
            "cluster_count": len(stored),
            "clusters": stored,
            "parent_topics": topics,
            "method": "token_similarity_cooccurrence_v1",
        }
        await self.repo.add_history(
            "clustering_run",
            {"market": market, "threshold": threshold},
            {"cluster_count": len(stored)},
        )
        return result

    async def list_clusters(self, market: str = DEFAULT_MARKET) -> dict[str, Any]:
        await self._ensure_ready()
        clusters = await self.repo.list_clusters(market)
        return {"market": market, "count": len(clusters), "clusters": clusters}

    async def list_topics(self, market: str = DEFAULT_MARKET) -> dict[str, Any]:
        await self._ensure_ready()
        topics = await self.repo.list_topics(market)
        return {"market": market, "count": len(topics), "topics": topics}


_service: KeywordsExplorerService | None = None


def get_keywords_explorer_service() -> KeywordsExplorerService:
    global _service
    if _service is None:
        _service = KeywordsExplorerService()
    return _service


def reset_keywords_explorer_service() -> KeywordsExplorerService:
    global _service
    reset_crawler_adapter()
    _service = KeywordsExplorerService()
    return _service
