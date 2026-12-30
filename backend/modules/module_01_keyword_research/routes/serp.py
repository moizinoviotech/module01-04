"""Live Google SERP search through SerpAPI. Any client query is accepted."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from modules.module_01_keyword_research.shared_services.serpapi import SerpApiError, search_google

router = APIRouter(prefix="/api/module-01/serp", tags=["Module 01 SERP"])


class SerpSearchRequest(BaseModel):
    q: str = Field(min_length=1)
    location: str | None = None
    hl: str = "en"
    gl: str = "us"
    google_domain: str = "google.com"
    device: str | None = None
    num: int = Field(default=10, ge=1, le=100)
    start: int = Field(default=0, ge=0)


async def _search(**kwargs: Any) -> dict[str, Any]:
    try:
        return await search_google(**kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SerpApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/search")
async def search_serp_get(
    q: str = Query(..., min_length=1),
    location: str | None = None,
    hl: str = "en",
    gl: str = "us",
    google_domain: str = "google.com",
    device: str | None = None,
    num: int = Query(default=10, ge=1, le=100),
    start: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return await _search(
        q=q,
        location=location,
        hl=hl,
        gl=gl,
        google_domain=google_domain,
        device=device,
        num=num,
        start=start,
    )


@router.post("/search")
async def search_serp_post(payload: SerpSearchRequest) -> dict[str, Any]:
    return await _search(**payload.model_dump())
