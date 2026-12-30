"""API routes for the global web crawler."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from features.global_crawler.crawler import get_global_crawler
from shared.security.admin import require_crawler_admin

router = APIRouter(prefix="/api/crawler/global", tags=["Global Crawler"])


class GlobalStartRequest(BaseModel):
    seeds: list[str] = Field(default_factory=list)
    max_urls: int | None = Field(default=None, ge=1, le=10000)
    render_js: bool = False


@router.get("/status")
async def global_status() -> dict:
    return await get_global_crawler().status()


@router.post("/start")
async def global_start(
    payload: GlobalStartRequest,
    _: None = Depends(require_crawler_admin),
) -> dict:
    return await get_global_crawler().start(
        payload.seeds or None,
        max_urls=payload.max_urls,
        render_js=payload.render_js,
    )


@router.get("/queue")
async def global_queue(limit: int = 100) -> dict:
    items = await get_global_crawler().queue(limit=limit)
    return {"queue": items, "count": len(items)}


@router.get("/stats")
async def global_stats() -> dict:
    return await get_global_crawler().stats()


@router.post("/stop")
async def global_stop(_: None = Depends(require_crawler_admin)) -> dict:
    await get_global_crawler().stop()
    return await get_global_crawler().status()
