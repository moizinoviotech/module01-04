"""AI visibility request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class AiImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]


class AiCheckRequest(BaseModel):
    prompt: str = Field(min_length=1)
    brand: str | None = None
    domain: str | None = None
