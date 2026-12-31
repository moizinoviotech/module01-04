"""SE-M02 Cannibalization Report routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from modules.module_01_keyword_research.cannibalization.schemas import CannibalReviewRequest, DomainRequest
from modules.module_01_keyword_research.keywords_explorer.crawler_integration.keyword_fetch import (
    crawl_domain_pages as crawl_module_domain_pages,
)
from modules.module_01_keyword_research.cannibalization.analysis import canonical_report_domain
from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    domain_matches,
    normalize_domain,
    parse_domain_input,
)
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError, get_module_repository
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01/cannibalization", tags=["Module 01 Cannibalization"])


@router.post("/run")
async def run_cannibalization(payload: DomainRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().run_cannibalization(str(user["id"]), payload.domain)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("")
async def list_cannibalization(domain: str | None = None, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    repo = get_module_repository()
    requested = canonical_report_domain(normalize_domain(domain) or domain or "") if domain else None
    cases = await repo.list_cannibal_cases(None, str(user["id"]))
    if requested:
        cases = [
            case
            for case in cases
            if canonical_report_domain(str(case.get("domain") or "")) == requested
            or domain_matches(str(case.get("domain") or ""), requested)
            or domain_matches(requested, str(case.get("domain") or ""))
        ]
    details = await repo.list_cannibal_details([str(case["id"]) for case in cases])
    detailed = [
        {
            **case,
            "competing_urls": (details.get(str(case["id"])) or {}).get("competing_urls") or [],
            "history": (details.get(str(case["id"])) or {}).get("history") or [],
        }
        for case in cases
    ]
    return {"count": len(detailed), "cases": detailed}


@router.patch("/{case_id}")
async def review_cannibalization(
    case_id: str,
    payload: CannibalReviewRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    if payload.review_status not in {"open", "reviewed", "dismissed"}:
        raise HTTPException(status_code=400, detail="Invalid review status")
    existing = await get_module_repository().get_cannibal_case(case_id)
    if not existing or str(existing.get("user_id")) != str(user["id"]):
        raise HTTPException(status_code=404, detail="Case not found")
    record = await get_module_repository().update_cannibal_case(
        case_id, review_status=payload.review_status, notes=payload.notes
    )
    if not record:
        raise HTTPException(status_code=404, detail="Case not found")
    return record


class CrawlDomainRequest(BaseModel):
    domain: str
    urls: list[str] = Field(default_factory=list)


@router.post("/crawl")
async def crawl_domain_pages(payload: CrawlDomainRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    """Bounded Module 01 local crawl to index pages before cannibalization analysis."""
    parsed = parse_domain_input(payload.domain)
    if not parsed:
        raise HTTPException(status_code=400, detail="Invalid domain")
    urls = [item.strip() for item in payload.urls if item and item.strip()][:5]
    result = await crawl_module_domain_pages(
        str(parsed["hostname"]),
        urls,
        path=str(parsed.get("path") or ""),
        start_url=str(parsed.get("start_url") or ""),
    )
    return {**result, "domain": canonical_report_domain(str(parsed["hostname"]))}
