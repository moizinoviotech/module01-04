"""SE-M04 Backlink Risk & Outreach routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.risk_outreach.repository import get_risk_repository
from modules.module_02_backlinks.risk_outreach.schemas import (
    ActionStatusRequest,
    FlagDecisionRequest,
    ManualFlagRequest,
    OutreachStageRequest,
    RiskScanRequest,
)
from modules.module_02_backlinks.risk_outreach.service import get_risk_service
from modules.module_02_backlinks.shared.auth import require_user

router = APIRouter(prefix="/api/module-02/risk-outreach", tags=["Module 02 Risk & Outreach"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.post("/scan")
async def scan_risk(payload: RiskScanRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_risk_service().scan(str(user["id"]), payload.domain)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/flags")
async def manual_flag(payload: ManualFlagRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_risk_service().manual_flag(
            str(user["id"]), payload.domain, payload.source_url, payload.target_url, payload.notes
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("")
async def risk_report(domain: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_risk_service().report(str(user["id"]), domain)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/flags/{flag_id}")
async def decide_flag(flag_id: str, payload: FlagDecisionRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_risk_service().decide(
            str(user["id"]), flag_id, payload.decision, payload.action_type, payload.notes
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/actions/{action_id}")
async def update_action(action_id: str, payload: ActionStatusRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_risk_service().update_action(str(user["id"]), action_id, payload.status, payload.notes)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/outreach/{kind}/{row_id}")
async def move_outreach(
    kind: str, row_id: str, payload: OutreachStageRequest, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    try:
        return await get_risk_service().move_outreach(str(user["id"]), kind, row_id, payload.stage, payload.notes)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/health")
async def risk_health() -> dict[str, Any]:
    repo = get_risk_repository()
    return {"feature": "risk-outreach", "tables_ready": await repo.tables_ready()}
