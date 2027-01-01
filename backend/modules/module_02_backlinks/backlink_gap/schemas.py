"""AH-I05 Backlink Intelligence & Content Gap request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class GapRecheckRequest(BaseModel):
    domain: str = Field(min_length=1)
    competitors: list[str] = Field(default_factory=list)


class GapStatusRequest(BaseModel):
    status: str
    notes: str | None = None
