"""AH-M10 SEO Toolbar routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from modules.module_03_technical_audit.bot_analytics.repository import Module03Error
from modules.module_03_technical_audit.seo_toolbar.service import get_toolbar_service
from modules.module_03_technical_audit.shared.auth import require_user

router = APIRouter(prefix="/api/module-03/toolbar", tags=["Module 03 SEO Toolbar"])


class CheckerRequest(BaseModel):
    checker: str
    url: str | None = None
    domain: str | None = None
    keyword: str | None = None


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module03Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 03 request failed")


@router.get("/inspect")
async def inspect_url(url: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_toolbar_service().inspect(url)
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.post("/check")
async def run_checker(payload: CheckerRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_toolbar_service().check(payload.checker, payload.model_dump())
    except Module03Error as exc:
        raise _http_error(exc) from exc


@router.get("/compare")
async def compare_with_audit(url: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_toolbar_service().compare(str(user["id"]), url)
    except Module03Error as exc:
        raise _http_error(exc) from exc
