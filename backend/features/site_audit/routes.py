"""API routes for the Site Audit feature and project crawls."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from features.site_audit.crawler import get_site_audit_crawler
from shared.crawler.store import get_store
from shared.security.authentication import get_current_user, require_project_owner

router = APIRouter(prefix="/api/v1/site-audit", tags=["Site Audit"])
audit_router = APIRouter(prefix="/api/crawler/audit", tags=["Site Audit Crawler"])


class AuditStartRequest(BaseModel):
    project_id: str
    url: str
    max_urls: int | None = Field(default=None, ge=1, le=10000)
    concurrency: int | None = Field(default=None, ge=1, le=10)
    urls_per_minute: float | None = Field(default=None, ge=1, le=600)
    max_depth: int | None = Field(default=None, ge=0, le=50)
    include_subdomains: bool = False
    render_js: bool = False


@router.get("/health")
async def feature_health() -> dict[str, str]:
    """Report that the Site Audit feature router is available."""
    return {"feature": "site-audit", "status": "ok"}


async def _owned_crawl(crawl_id: str, user: dict[str, Any]) -> dict[str, Any]:
    crawl = await get_store().get_project_crawl(crawl_id)
    if not crawl:
        raise HTTPException(status_code=404, detail="Crawl not found")
    await require_project_owner(str(crawl["project_id"]), user)
    return crawl


@audit_router.post("/start")
async def audit_start(
    payload: AuditStartRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    await require_project_owner(payload.project_id, user)
    try:
        crawl = await get_site_audit_crawler().start(
            project_id=payload.project_id,
            start_url=payload.url,
            max_urls=payload.max_urls,
            concurrency=payload.concurrency,
            urls_per_minute=payload.urls_per_minute,
            max_depth=payload.max_depth,
            include_subdomains=payload.include_subdomains,
            render_js=payload.render_js,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"crawl_id": crawl["id"], "status": crawl.get("status"), "start_url": crawl.get("start_url")}


@audit_router.get("/{crawl_id}/status")
async def audit_status(
    crawl_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    crawl = await _owned_crawl(crawl_id, user)
    discovered = int(crawl.get("urls_discovered") or 0)
    crawled = int(crawl.get("urls_crawled") or 0)
    progress = 0.0
    if discovered:
        progress = round(min(100.0, (crawled / discovered) * 100), 2)
    elif crawl.get("status") == "completed":
        progress = 100.0
    return {
        "crawl_id": crawl_id,
        "status": crawl.get("status"),
        "start_url": crawl.get("start_url"),
        "urls_crawled": crawled,
        "urls_discovered": discovered,
        "progress_percent": progress,
        "error": crawl.get("error"),
        "started_at": crawl.get("started_at"),
        "finished_at": crawl.get("finished_at"),
    }


@audit_router.get("/{crawl_id}/results")
async def audit_results(
    crawl_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    await _owned_crawl(crawl_id, user)
    from features.site_audit.audit_results import apply_crawl_wide_issues

    results = apply_crawl_wide_issues(await get_store().list_audit_results(crawl_id))
    return {"crawl_id": crawl_id, "count": len(results), "results": results}


@audit_router.get("/project/{project_id}/history")
async def audit_history(
    project_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    await require_project_owner(project_id, user)
    crawls = await get_store().list_project_crawls(project_id)
    return {"project_id": project_id, "count": len(crawls), "crawls": crawls}


@audit_router.post("/{crawl_id}/cancel")
async def audit_cancel(
    crawl_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    await _owned_crawl(crawl_id, user)
    crawl = await get_site_audit_crawler().cancel(crawl_id)
    if not crawl:
        raise HTTPException(status_code=404, detail="Crawl not found")
    return {"crawl_id": crawl_id, "status": crawl.get("status")}
