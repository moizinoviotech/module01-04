"""AH-M05 Unlinked Mentions & Prospects request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class UnlinkedRunRequest(BaseModel):
    brand: str = Field(min_length=2)
    domain: str = Field(min_length=1)
    competitors: list[str] = Field(default_factory=list)


class UnlinkedImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]


class MentionStatusRequest(BaseModel):
    status: str
    notes: str | None = None


class ProspectStatusRequest(BaseModel):
    status: str
    notes: str | None = None
