"""AH-I09 GSC Insights API routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_01_keyword_research.gsc_insights.schemas import (
    CtrRequest,
    GscAnalyzeRequest,
    GscImportRequest,
    GscPropertyRequest,
)
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.metrics import ctr
from modules.module_01_keyword_research.shared_services.repository import get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01/gsc", tags=["Module 01 GSC Insights"])


@router.get("/status")
async def gsc_status(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return await get_keyword_research_service().gsc_status(str(user["id"]))


@router.post("/properties")
async def add_gsc_property(payload: GscPropertyRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    property_url = payload.property_url.strip()
    if not property_url:
        raise HTTPException(status_code=400, detail="property_url is required")
    from modules.module_01_keyword_research.shared_services.google_search_console import gsc_configured

    status = "connected" if gsc_configured() else "disconnected"
    return await get_module_repository().upsert_gsc_property(str(user["id"]), property_url, status)


@router.post("/ctr")
async def calculate_ctr(payload: CtrRequest) -> dict[str, Any]:
    return ctr(payload.clicks, payload.impressions)


@router.post("/analyze")
async def analyze_gsc(payload: GscAnalyzeRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    del user
    return await get_keyword_research_service().analyze_gsc_rows(payload.rows, payload.totals)


@router.post("/properties/{property_id}/import")
async def import_gsc_rows(
    property_id: str,
    payload: GscImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_gsc_rows(
            property_id, str(user["id"]), payload.rows, payload.source, payload.totals
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/properties/{property_id}/refresh")
async def refresh_gsc_rows(
    property_id: str,
    start: str | None = None,
    end: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().refresh_gsc_metrics(
            property_id, str(user["id"]), start=start, end=end
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.get("/properties/{property_id}/reports")
async def gsc_reports(
    property_id: str,
    start: str | None = None,
    end: str | None = None,
    compare_start: str | None = None,
    compare_end: str | None = None,
    brand: str | None = None,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        brand_terms = [item.strip() for item in (brand or "").split(",") if item.strip()]
        return await get_keyword_research_service().gsc_reports(
            property_id,
            str(user["id"]),
            start=start,
            end=end,
            compare_start=compare_start,
            compare_end=compare_end,
            brand_terms=brand_terms,
        )
    except Module01Error as exc:
        raise http_error(exc) from exc
