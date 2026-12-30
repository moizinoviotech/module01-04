"""Pydantic request and response schemas for Keywords Explorer."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DomainDiscoverRequest(BaseModel):
    domain: str = Field(..., min_length=1, max_length=2048)
    market: str = Field(default="default", min_length=1, max_length=32)
    language: str = Field(default="en", min_length=2, max_length=16)
    limit: int = Field(default=50, ge=1, le=200)
    keyword: str | None = Field(default=None, max_length=200)


class SeedDiscoverRequest(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)
    market: str = Field(default="default", min_length=1, max_length=32)
    language: str = Field(default="en", min_length=2, max_length=16)
    limit: int = Field(default=50, ge=1, le=200)
    domain: str | None = Field(default=None, max_length=2048)


class SaveKeywordRequest(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=200)
    market: str = Field(default="default", min_length=1, max_length=32)
    language: str = Field(default="en", min_length=2, max_length=16)
    source: str = Field(default="manual", min_length=1, max_length=64)


class ClusteringRunRequest(BaseModel):
    market: str = Field(default="default", min_length=1, max_length=32)
    language: str = Field(default="en", min_length=2, max_length=16)
    threshold: float | None = Field(default=None, ge=0.05, le=0.95)


class PaginatedKeywordsResponse(BaseModel):
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int


class ErrorResponse(BaseModel):
    detail: str
