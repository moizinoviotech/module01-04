"""API routes for the Keywords Explorer feature."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from modules.module_01_keyword_research.keywords_explorer.repository import KeywordRepositoryError
from modules.module_01_keyword_research.keywords_explorer.schemas import (
    ClusteringRunRequest,
    DomainDiscoverRequest,
    SaveKeywordRequest,
    SeedDiscoverRequest,
)
from modules.module_01_keyword_research.keywords_explorer.service import (
    KeywordsExplorerError,
    get_keywords_explorer_service,
)

router = APIRouter(prefix="/api/v1/keywords-explorer", tags=["Keywords Explorer"])
module_router = APIRouter(prefix="/api/module-01/keywords", tags=["Module 01 Keywords Explorer"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, KeywordsExplorerError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, KeywordRepositoryError):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=500, detail="Keywords Explorer request failed")


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Keywords Explorer feature router is available."""
    return {"feature": "keywords-explorer", "status": "ok"}


@module_router.get("/health")
async def module_health() -> dict[str, str]:
    return {"feature": "module-01-keywords-explorer", "status": "ok"}


@module_router.post("/discover/domain")
async def discover_domain(payload: DomainDiscoverRequest) -> dict[str, Any]:
    try:
        result = await get_keywords_explorer_service().discover_domain(
            payload.domain,
            market=payload.market,
            language=payload.language,
            limit=payload.limit,
        )
        seed = (payload.keyword or "").strip().lower()
        if seed:
            rows = result.get("discovered_keywords") or result.get("keywords") or []
            matched = [
                row for row in rows
                if seed in str(row.get("keyword") or "").lower()
                or seed in str(row.get("normalized_keyword") or "").lower()
            ]
            if matched:
                result = {
                    **result,
                    "discovered_keywords": matched,
                    "keywords": matched,
                    "matching": matched,
                    "count": len(matched),
                    "total_discovered": len(rows),
                    "seed_filter": payload.keyword,
                }
        return result
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.post("/discover/seed")
async def discover_seed(payload: SeedDiscoverRequest) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().discover_seed(
            payload.keyword,
            market=payload.market,
            language=payload.language,
            limit=payload.limit,
            domain=payload.domain,
        )
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.post("")
async def save_keyword(payload: SaveKeywordRequest) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().save_keyword(
            payload.keyword,
            market=payload.market,
            language=payload.language,
            source=payload.source,
        )
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.get("")
async def list_keywords(
    q: str | None = None,
    intent: str | None = None,
    cluster_id: str | None = None,
    source: str | None = None,
    market: str = "default",
    language: str = "en",
    min_difficulty: float | None = Query(default=None, ge=0, le=100),
    max_difficulty: float | None = Query(default=None, ge=0, le=100),
    min_volume: float | None = None,
    max_volume: float | None = None,
    min_cpc: float | None = None,
    max_cpc: float | None = None,
    treat_null_as_zero: bool = False,
    device: str | None = None,
    sort: str = "keyword",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().list_keywords(
            q=q,
            intent=intent,
            cluster_id=cluster_id,
            source=source,
            market=market,
            language=language,
            min_difficulty=min_difficulty,
            max_difficulty=max_difficulty,
            min_volume=min_volume,
            max_volume=max_volume,
            min_cpc=min_cpc,
            max_cpc=max_cpc,
            treat_null_as_zero=treat_null_as_zero,
            device=device,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.post("/refresh")
async def refresh_saved_keywords(
    market: str = "default",
    language: str = "en",
) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().refresh_saved_keywords(
            market=market,
            language=language,
        )
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc


class VolumeRefreshRequest(BaseModel):
    keyword_ids: list[str] | None = None
    limit: int = 100


@module_router.post("/metrics/refresh")
async def refresh_volume_metrics(payload: VolumeRefreshRequest) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().refresh_volume_metrics(
            payload.keyword_ids,
            limit=payload.limit,
        )
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.post("/metrics/refresh-dataforseo")
async def refresh_volume_metrics_dataforseo(payload: VolumeRefreshRequest) -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().refresh_volume_metrics_dataforseo(
            payload.keyword_ids,
            limit=payload.limit,
        )
    except (KeywordsExplorerError, KeywordRepositoryError) as exc:
        raise _http_error(exc) from exc


@module_router.get("/clusters")
async def list_clusters(market: str = "default") -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().list_clusters(market)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc


@module_router.get("/topics")
async def list_topics(market: str = "default") -> dict[str, Any]:
    try:
        return await get_keywords_explorer_service().list_topics(market)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc


@module_router.post("/clustering/run")
async def run_clustering(payload: ClusteringRunRequest = ClusteringRunRequest()) -> dict[str, Any]:
    body = payload
    try:
        return await get_keywords_explorer_service().run_clustering(
            market=body.market,
            language=body.language,
            threshold=body.threshold,
        )
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc


@module_router.get("/{keyword_id}")
async def get_keyword(keyword_id: str) -> dict[str, Any]:
    try:
        record = await get_keywords_explorer_service().get_keyword(keyword_id)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc
    if not record:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return record


@module_router.get("/{keyword_id}/related")
async def related_keywords(
    keyword_id: str,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    try:
        record = await get_keywords_explorer_service().related(keyword_id, limit=limit)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc
    if not record:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return record


@module_router.get("/{keyword_id}/difficulty")
async def keyword_difficulty(keyword_id: str) -> dict[str, Any]:
    try:
        record = await get_keywords_explorer_service().difficulty(keyword_id)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc
    if not record:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return record


@module_router.delete("/{keyword_id}")
async def delete_keyword(keyword_id: str) -> dict[str, Any]:
    try:
        deleted = await get_keywords_explorer_service().delete_keyword(keyword_id)
    except KeywordRepositoryError as exc:
        raise _http_error(exc) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Keyword not found")
    return {"deleted": True, "keyword_id": keyword_id, "crawler_records_deleted": False}
