"""Web Analytics request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class AnalyticsSiteRequest(BaseModel):
    name: str
    domain: str


class AnalyticsEventRequest(BaseModel):
    event_name: str
    visitor_id: str | None = None
    session_id: str | None = None
    page_url: str | None = None
    referrer: str | None = None
    source: str | None = None
    device: str | None = None
    browser: str | None = None
    country: str | None = None
    is_exit: bool = False
    is_conversion: bool = False
    occurred_at: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class FunnelRequest(BaseModel):
    name: str
    steps: list[str]


class GaImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]
