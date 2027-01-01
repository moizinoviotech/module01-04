"""AH-M03 Bot Analytics routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.bot_analytics.schemas import (
    BotImportRequest,
    BotIngestRequest,
)
from modules.module_03_technical_audit.bot_analytics.service import get_bot_service
from modules.module_03_technical_audit.shared.auth import require_user

router = APIRouter(prefix="/api/module-03/bot-analytics", tags=["Module 03 Bot Analytics"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module03Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 03 request failed")


@router.post("/ingest")
async def ingest_requests(payload: BotIngestRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_bot_service().ingest(str(user["id"]), [row.model_dump() for row in payload.rows])
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.post("/import")
async def import_requests(payload: BotImportRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_bot_service().import_rows(
            str(user["id"]), payload.rows, payload.source, payload.log_text
        )
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.get("/report")
async def bot_report(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_bot_service().report(str(user["id"]))
    except Module03Error as exc:
        raise _http_error(exc) from exc
