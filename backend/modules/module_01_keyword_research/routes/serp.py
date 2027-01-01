"""Live Google SERP search. SerpAPI first, DataForSEO fallback. Any client query is accepted."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from modules.module_01_keyword_research.shared_services.live_serp import live_google_organic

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
        return await live_google_organic(**kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
        market=gl,
    )


@router.post("/search")
async def search_serp_post(payload: SerpSearchRequest) -> dict[str, Any]:
    data = payload.model_dump()
    data["market"] = data.get("gl")
    return await _search(**data)
