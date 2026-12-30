"""Rank Tracker request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class RankProjectRequest(BaseModel):
    name: str | None = None
    domain: str
    country: str = "US"
    city: str | None = None
    language: str = "en"
    search_engine: str = "google"
    device: str = "desktop"


class TrackKeywordRequest(BaseModel):
    keyword: str
    tags: list[str] = Field(default_factory=list)
    group_name: str | None = None


class CompetitorRequest(BaseModel):
    domain: str


class RankingImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]


class AlertRequest(BaseModel):
    threshold: int = Field(..., ge=1, le=100)
    tracked_keyword_id: str | None = None
