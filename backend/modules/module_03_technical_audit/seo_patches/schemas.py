"""AH-M07 SEO Patches request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class PatchCreateRequest(BaseModel):
    page_url: str = Field(min_length=1)
    page_title: str | None = None
    field: str
    current_value: str = ""
    proposed_value: str = ""
    reason: str | None = None


class PatchSuggestRequest(BaseModel):
    domain: str | None = None


class PatchDecisionRequest(BaseModel):
    notes: str | None = None


class PatchNoteRequest(BaseModel):
    notes: str | None = None
