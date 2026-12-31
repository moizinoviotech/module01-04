"""SE-M07 Map Rank Tracker API routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from modules.module_01_keyword_research.map_rank_tracker.schemas import MapCheckRequest, MapImportRequest, MapProjectRequest
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError, get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01/map-rank", tags=["Module 01 Map Rank Tracker"])


@router.post("/projects")
async def create_map_project(payload: MapProjectRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().create_map_project(str(user["id"]), payload.model_dump())
    except (Module01Error, ModuleRepositoryError, ValueError) as exc:
        raise http_error(exc) from exc


@router.get("/projects")
async def list_map_projects(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    rows = await get_module_repository().list_map_projects(str(user["id"]))
    return {"items": rows, "count": len(rows)}


@router.get("/projects/{project_id}")
async def get_map_project(
    project_id: str,
    keyword: str | None = None,
    tracked_on: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().map_detail(
            project_id, str(user["id"]), keyword=keyword, tracked_on=tracked_on
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/check")
async def check_map_rankings(
    project_id: str,
    payload: MapCheckRequest | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().check_map_rankings(
            project_id, str(user["id"]), keyword=(payload.keyword if payload else None)
        )
    except (Module01Error, ModuleRepositoryError, ValueError) as exc:
        raise http_error(exc) from exc


@router.post("/projects/{project_id}/import")
async def import_map_rankings(
    project_id: str,
    payload: MapImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_map_rankings(
            project_id, str(user["id"]), payload.rows, payload.source
        )
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("/projects/{project_id}/compare")
async def compare_map_rankings(
    project_id: str,
    date_a: str,
    date_b: str,
    keyword: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().compare_map_dates(
            project_id, str(user["id"]), date_a, date_b, keyword
        )
    except Module01Error as exc:
        raise http_error(exc) from exc
