"""Ahrefs Site Explorer routes for licensed DR/UR and backlinks."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from modules.module_02_backlinks.ahrefs.client import AhrefsApiError
from modules.module_02_backlinks.ahrefs.service import (
    ahrefs_status,
    fetch_backlinks,
    fetch_backlinks_stats,
    fetch_domain_rating,
    fetch_referring_domains,
    fetch_url_rating,
    harvest_ahrefs_profile,
)
from modules.module_02_backlinks.dr_ur.repository import Module02Error

router = APIRouter(prefix="/api/module-02/ahrefs", tags=["Module 02 Ahrefs"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, AhrefsApiError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Ahrefs request failed")


@router.get("/status")
async def status() -> dict[str, Any]:
    return await ahrefs_status()


@router.get("/domain-rating")
async def domain_rating(target: str = Query(..., min_length=1)) -> dict[str, Any]:
    try:
        return await fetch_domain_rating(target)
    except AhrefsApiError as exc:
        raise _http_error(exc) from exc


@router.get("/url-rating")
async def url_rating(target: str = Query(..., min_length=1)) -> dict[str, Any]:
    try:
        return await fetch_url_rating(target)
    except AhrefsApiError as exc:
        raise _http_error(exc) from exc


@router.get("/backlinks-stats")
async def backlinks_stats(
    target: str = Query(..., min_length=1),
    mode: str = "subdomains",
) -> dict[str, Any]:
    try:
        return await fetch_backlinks_stats(target, mode=mode)
    except AhrefsApiError as exc:
        raise _http_error(exc) from exc


@router.get("/backlinks")
async def backlinks(
    target: str = Query(..., min_length=1),
    limit: int = 20,
    mode: str = "subdomains",
) -> dict[str, Any]:
    try:
        return await fetch_backlinks(target, limit=limit, mode=mode)
    except AhrefsApiError as exc:
        raise _http_error(exc) from exc


@router.get("/referring-domains")
async def referring_domains(
    target: str = Query(..., min_length=1),
    limit: int = 20,
    mode: str = "subdomains",
) -> dict[str, Any]:
    try:
        return await fetch_referring_domains(target, limit=limit, mode=mode)
    except AhrefsApiError as exc:
        raise _http_error(exc) from exc


@router.post("/refresh")
async def refresh(target: str = Query(..., min_length=1), url: str | None = None) -> dict[str, Any]:
    try:
        return await harvest_ahrefs_profile(target, url)
    except (AhrefsApiError, Module02Error) as exc:
        raise _http_error(exc) from exc
