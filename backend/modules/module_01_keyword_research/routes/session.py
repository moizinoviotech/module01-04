"""Module 01 session and integration status routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from modules.module_01_keyword_research.schemas.common import SessionRequest
from modules.module_01_keyword_research.shared_services.auth import create_session
from modules.module_01_keyword_research.shared_services.integrations import integration_status

router = APIRouter(prefix="/api/module-01", tags=["Module 01 Keyword Research"])


@router.post("/session")
async def session(payload: SessionRequest) -> dict[str, Any]:
    try:
        return await create_session(payload.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/integrations")
async def integrations() -> dict[str, Any]:
    return integration_status()
