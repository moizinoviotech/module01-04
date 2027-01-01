"""AH-M01 Domain Rating and URL Rating routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from modules.module_02_backlinks.dr_ur.repository import Module02Error
from modules.module_02_backlinks.dr_ur.schemas import DomainCrawlRequest, RatingObservationRequest
from modules.module_02_backlinks.dr_ur.service import get_domain_url_rating_service

router = APIRouter(prefix="/api/module-02", tags=["Module 02 DR & UR"])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, Module02Error):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Module 02 request failed")


@router.get("/dr-ur")
async def lookup_ratings(
    domain: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    try:
        return await get_domain_url_rating_service().lookup(domain=domain, url=url)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/dr-ur/compare")
async def compare_ratings(
    left: str = Query(..., min_length=1),
    right: str = Query(..., min_length=1),
    left_url: str | None = None,
    right_url: str | None = None,
) -> dict[str, Any]:
    try:
        return await get_domain_url_rating_service().compare(
            left,
            right,
            left_url=left_url,
            right_url=right_url,
        )
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.get("/dr-ur/history")
async def observation_history(
    domain: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    try:
        return await get_domain_url_rating_service().history(domain=domain, url=url)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/dr-ur/crawl")
async def crawl_domain_ratings(payload: DomainCrawlRequest) -> dict[str, Any]:
    try:
        return await get_domain_url_rating_service().crawl(payload.domain or "", payload.url)
    except Module02Error as exc:
        raise _http_error(exc) from exc


@router.post("/dr-ur/observations")
async def import_observation(payload: RatingObservationRequest) -> dict[str, Any]:
    try:
        return await get_domain_url_rating_service().import_observation(payload.model_dump())
    except Module02Error as exc:
        raise _http_error(exc) from exc
