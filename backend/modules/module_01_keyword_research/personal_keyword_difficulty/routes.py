"""SE-M01 Personal Keyword Difficulty routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from modules.module_01_keyword_research.personal_keyword_difficulty.schemas import PersonalKdRequest
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.repository import ModuleRepositoryError
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01", tags=["Module 01 Personal Keyword Difficulty"])


@router.post("/personal-kd")
async def personal_kd(payload: PersonalKdRequest, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().personal_kd(str(user["id"]), payload.domain, payload.keyword)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc


@router.get("/personal-kd/history")
async def personal_kd_history(
    domain: str | None = None, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().personal_kd_history(str(user["id"]), domain)
    except (Module01Error, ModuleRepositoryError) as exc:
        raise http_error(exc) from exc
