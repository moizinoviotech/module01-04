"""AH-I05 Backlink Intelligence & Content Gap routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_02_backlinks.backlink_gap.repository import Module02Error
from modules.module_02_backlinks.backlink_gap.schemas import GapRecheckRequest, GapStatusRequest
from modules.module_02_backlinks.backlink_gap.service import get_gap_service
from modules.module_02_backlinks.shared.auth import require_user

router = APIRouter(prefix="/api/module-02", tags=["Module 02 Backlink Intelligence"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.post("/backlink-gap/recheck")
async def recheck_backlink_gap(payload: GapRecheckRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_gap_service().recheck(str(user["id"]), payload.domain, payload.competitors)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/backlink-gap")
async def backlink_gap_report(domain: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_gap_service().report(str(user["id"]), domain)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/backlink-gap/gaps/{gap_id}")
async def review_gap(gap_id: str, payload: GapStatusRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_gap_service().update_gap(str(user["id"]), gap_id, payload.status, payload.notes)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/backlink-gap/links/{row_id}")
async def review_link(row_id: str, payload: GapStatusRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_gap_service().update_link(str(user["id"]), row_id, payload.status, payload.notes)
    except Module02Error as exc:
        raise _http_error(exc) from exc
