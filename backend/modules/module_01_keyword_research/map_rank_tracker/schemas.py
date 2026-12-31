"""Map Rank Tracker request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class MapProjectRequest(BaseModel):
    keyword: str
    keywords: list[str] = Field(default_factory=list)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(..., gt=0)
    grid_size: int = Field(default=5, ge=3, le=15)
    business_name: str | None = None
    domain: str | None = None
    location_label: str | None = None


class MapImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]


class MapCheckRequest(BaseModel):
    keyword: str | None = None
