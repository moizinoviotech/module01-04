"""Request bodies for AH-M01 Domain Rating and URL Rating."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DomainCrawlRequest(BaseModel):
    domain: str | None = None
    url: str | None = None


class RatingObservationRequest(BaseModel):
    metric: str
    target: str | None = None
    domain: str | None = None
    url: str | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    provider: str | None = None
    scale: str = "0-100"
    licensed: bool = False
    source: str
    observed_at: str | None = None
