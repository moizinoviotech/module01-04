"""AH-M05 Unlinked Mentions & Prospects routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from modules.module_02_backlinks.shared.auth import require_user
from modules.module_02_backlinks.unlinked.repository import Module02Error
from modules.module_02_backlinks.unlinked.schemas import (
    MentionStatusRequest,
    ProspectStatusRequest,
    UnlinkedImportRequest,
    UnlinkedRunRequest,
)
from modules.module_02_backlinks.unlinked.service import get_unlinked_service

router = APIRouter(prefix="/api/module-02", tags=["Module 02 Unlinked Mentions"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.post("/unlinked-mentions/run")
async def run_unlinked(payload: UnlinkedRunRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_unlinked_service().run(
            str(user["id"]), payload.brand, payload.domain, payload.competitors
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/unlinked-mentions")
async def list_unlinked(
    domain: str | None = None, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    try:
        return await get_unlinked_service().report(str(user["id"]), domain)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/unlinked-mentions/import")
async def import_unlinked(payload: UnlinkedImportRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_unlinked_service().import_mentions(str(user["id"]), payload.rows, payload.source)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/unlinked-mentions/mentions/{mention_id}")
async def review_mention(
    mention_id: str,
    payload: MentionStatusRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_unlinked_service().update_mention(
            str(user["id"]), mention_id, payload.status, payload.notes
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.patch("/unlinked-mentions/prospects/{prospect_id}")
async def review_prospect(
    prospect_id: str,
    payload: ProspectStatusRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_unlinked_service().update_prospect(
            str(user["id"]), prospect_id, payload.status, payload.notes
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc
