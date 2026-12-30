"""GSC Insights request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class GscPropertyRequest(BaseModel):
    property_url: str


class GscAnalyzeRequest(BaseModel):
    rows: list[dict[str, Any]]
    totals: dict[str, Any] | None = None


class GscImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]
    totals: dict[str, Any] | None = None


class CtrRequest(BaseModel):
    clicks: int = Field(..., ge=0)
    impressions: int = Field(..., ge=0)
