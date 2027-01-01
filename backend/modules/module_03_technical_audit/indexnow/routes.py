"""AH-M08 IndexNow routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.indexnow.schemas import (
    IndexNowImportRequest,
    IndexNowObserveRequest,
    IndexNowSubmitRequest,
)
from modules.module_03_technical_audit.indexnow.service import get_indexnow_service
from modules.module_03_technical_audit.shared.auth import require_user

router = APIRouter(prefix="/api/module-03/indexnow", tags=["Module 03 IndexNow"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module03Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 03 request failed")


@router.post("/submit")
async def submit_urls(payload: IndexNowSubmitRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_indexnow_service().submit(str(user["id"]), payload.model_dump())
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.post("/observe")
async def observe_url(payload: IndexNowObserveRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_indexnow_service().observe(str(user["id"]), payload.model_dump())
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.post("/observations/import")
async def import_observations(payload: IndexNowImportRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_indexnow_service().import_observations(str(user["id"]), payload.rows, payload.source)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.get("/report")
async def indexnow_report(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_indexnow_service().report(str(user["id"]))
    except Module03Error as exc:
        raise _http_error(exc) from exc
