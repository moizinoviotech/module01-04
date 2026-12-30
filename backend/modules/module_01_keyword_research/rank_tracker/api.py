"""AH-I04 / SE-I04 rank tracking API routes."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends

from modules.module_01_keyword_research.rank_tracker.schemas import (
    AlertRequest,
    CompetitorRequest,
    RankProjectRequest,
    RankProjectUpdateRequest,
    RankingImportRequest,
    TrackKeywordRequest,
    TrackKeywordsRequest,
)
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError, get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01/rank-tracker", tags=["Module 01 Rank Tracker"])


@router.post("/projects")
async def create_rank_project(payload: RankProjectRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().create_rank_project(str(user["id"]), payload.model_dump())
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.patch("/projects/{project_id}")
async def update_rank_project(
    project_id: str,
    payload: RankProjectUpdateRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().update_rank_project(
            project_id, str(user["id"]), payload.model_dump(exclude_unset=True)
        )
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.get("/projects")
async def list_rank_projects(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    rows = await get_module_repository().list_rank_projects(str(user["id"]))
    return {"items": rows, "count": len(rows)}


@router.delete("/projects/{project_id}")
async def delete_rank_project(project_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().delete_rank_project(project_id, str(user["id"]))
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.get("/projects/{project_id}/keywords")
async def list_tracked_keywords(project_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        await get_keyword_research_service().require_project(project_id, str(user["id"]))
        rows = await get_module_repository().list_tracked_keywords(project_id)
        competitors = await get_module_repository().list_competitors(project_id)
        return {"items": rows, "competitors": competitors, "count": len(rows)}
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/keywords")
async def add_tracked_keyword(
    project_id: str,
    payload: TrackKeywordRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().add_tracked_keyword(project_id, str(user["id"]), payload.model_dump())
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/keywords/bulk")
async def add_tracked_keywords(
    project_id: str,
    payload: TrackKeywordsRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().add_tracked_keywords(project_id, str(user["id"]), payload.model_dump())
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.delete("/projects/{project_id}/keywords/{keyword_id}")
async def delete_tracked_keyword(
    project_id: str,
    keyword_id: str,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().delete_tracked_keyword(project_id, str(user["id"]), keyword_id)
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/competitors")
async def add_competitor(
    project_id: str,
    payload: CompetitorRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().add_competitor(project_id, str(user["id"]), payload.domain)
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.delete("/projects/{project_id}/competitors/{competitor_id}")
async def delete_competitor(
    project_id: str,
    competitor_id: str,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().delete_competitor(project_id, str(user["id"]), competitor_id)
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/check")
async def check_rankings(project_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().check_rankings(project_id, str(user["id"]))
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/rankings/import")
async def import_rankings(
    project_id: str,
    payload: RankingImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_rankings(
            project_id, str(user["id"]), payload.rows, payload.source
        )
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.get("/projects/{project_id}/reports")
async def ranking_reports(project_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().ranking_reports(project_id, str(user["id"]))
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/alerts")
async def create_alert(
    project_id: str,
    payload: AlertRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().create_alert(
            project_id, str(user["id"]), payload.threshold, payload.tracked_keyword_id
        )
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc


@router.get("/projects/{project_id}/alerts")
async def list_alerts(project_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        await get_keyword_research_service().require_project(project_id, str(user["id"]))
        repo = get_module_repository()
        alerts, events = await asyncio.gather(
            repo.list_alerts(project_id),
            repo.list_alert_events(project_id),
        )
        return {"alerts": alerts, "events": events}
    except (Module01Error, ModuleRepositoryError, PermissionError) as exc:
        raise http_error(exc) from exc
