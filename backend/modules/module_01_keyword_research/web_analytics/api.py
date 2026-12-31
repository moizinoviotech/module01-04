"""AH-I09 Web Analytics API routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service
from modules.module_01_keyword_research.web_analytics.schemas import (
    AnalyticsEventRequest,
    AnalyticsSiteRequest,
    FunnelRequest,
    GaImportRequest,
)

router = APIRouter(prefix="/api/module-01/analytics", tags=["Module 01 Web Analytics"])


@router.post("/sites")
async def create_analytics_site(
    payload: AnalyticsSiteRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    return await get_module_repository().create_analytics_site(
        user_id=str(user["id"]), name=payload.name, domain=payload.domain
    )


@router.get("/sites")
async def list_analytics_sites(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    rows = await get_module_repository().list_analytics_sites(str(user["id"]))
    return {"items": rows, "count": len(rows)}


@router.post("/sites/{site_id}/collect")
async def collect_event(site_id: str, payload: AnalyticsEventRequest) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().collect_analytics_event(site_id, payload.model_dump())
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.get("/sites/{site_id}/dashboard")
async def analytics_dashboard(
    site_id: str,
    start: str | None = None,
    end: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().analytics_dashboard(
            site_id, str(user["id"]), start=start, end=end
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/sites/{site_id}/ga-refresh")
async def refresh_ga_metrics(
    site_id: str,
    start: str | None = None,
    end: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().refresh_ga_metrics(
            site_id, str(user["id"]), start=start, end=end
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/sites/{site_id}/ga-import")
async def import_ga_rows(
    site_id: str,
    payload: GaImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_ga_rows(
            site_id, str(user["id"]), payload.rows, payload.source
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/sites/{site_id}/funnels")
async def create_funnel(
    site_id: str,
    payload: FunnelRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    site = await get_module_repository().get_analytics_site(site_id)
    if not site or str(site.get("user_id")) != str(user["id"]):
        raise HTTPException(status_code=404, detail="Analytics site not found")
    return await get_module_repository().create_funnel(site_id=site_id, name=payload.name, steps=payload.steps)
