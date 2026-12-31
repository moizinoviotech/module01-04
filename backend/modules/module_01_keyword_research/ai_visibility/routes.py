"""SE-I04 AI Search Visibility routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from modules.module_01_keyword_research.ai_visibility.schemas import AiCheckRequest, AiImportRequest
from modules.module_01_keyword_research.shared_services.auth import require_user
from modules.module_01_keyword_research.shared_services.errors import http_error
from modules.module_01_keyword_research.shared_services.service import Module01Error, get_keyword_research_service

router = APIRouter(prefix="/api/module-01/ai-visibility", tags=["Module 01 AI Search Visibility"])


@router.get("")
async def ai_visibility(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return await get_keyword_research_service().ai_visibility(str(user["id"]))


@router.post("/check")
async def check_ai_visibility(
    payload: AiCheckRequest, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().check_ai_mention(
            str(user["id"]), payload.prompt, payload.brand, payload.domain
        )
    except Module01Error as exc:
        raise http_error(exc) from exc


@router.post("/import")
async def import_ai_visibility(
    payload: AiImportRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    try:
        return await get_keyword_research_service().import_ai_mentions(
            str(user["id"]), payload.rows, payload.source
        )
    except Module01Error as exc:
        raise http_error(exc) from exc
