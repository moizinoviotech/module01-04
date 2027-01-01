"""Authority Score & Network Graph routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from modules.module_02_backlinks.authority.service import get_authority_service
from modules.module_02_backlinks.dr_ur.repository import Module02Error

router = APIRouter(prefix="/api/module-02", tags=["Module 02 Authority Network"])


class AuthorityCrawlRequest(BaseModel):
    domain: str | None = None


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.get("/authority")
async def lookup_authority(domain: str | None = None) -> dict[str, Any]:
    try:
        return await get_authority_service().lookup(domain or "")
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/authority/crawl")
async def crawl_authority(payload: AuthorityCrawlRequest) -> dict[str, Any]:
    try:
        return await get_authority_service().crawl(payload.domain or "")
    except Module02Error as exc:
        raise _http_error(exc) from exc
