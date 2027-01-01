"""AH-M08 IndexNow request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class IndexNowSubmitRequest(BaseModel):
    host: str = Field(min_length=1)
    key: str = Field(min_length=8, max_length=128)
    action: str
    urls: list[str] = Field(min_length=1)
    key_location: str | None = None
    check_key_file: bool = True


class IndexNowObserveRequest(BaseModel):
    submission_id: str | None = None
    url: str = Field(min_length=1)
    indexing_status: str = Field(default="pending")
    note: str | None = None


class IndexNowImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]
