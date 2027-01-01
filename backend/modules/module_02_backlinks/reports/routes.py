"""SE-I08 Backlink & Link Building reports routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.reports.service import get_reports_service
from modules.module_02_backlinks.shared.auth import require_user

router = APIRouter(prefix="/api/module-02/reports", tags=["Module 02 Link Reports"])


class BulkReportRequest(BaseModel):
    domains: str = Field(min_length=1)


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.get("/profile")
async def profile_report(domain: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_reports_service().single_report(str(user["id"]), domain)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/bulk")
async def bulk_report(payload: BulkReportRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_reports_service().bulk_report(str(user["id"]), payload.domains)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/compare")
async def compare_report(left: str, right: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_reports_service().compare(str(user["id"]), left, right)
    except Module02Error as exc:
        raise _http_error(exc) from exc
