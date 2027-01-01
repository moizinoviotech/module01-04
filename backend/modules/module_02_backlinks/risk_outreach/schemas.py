"""SE-M04 Backlink Risk & Outreach request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class RiskScanRequest(BaseModel):
    domain: str = Field(min_length=1)


class ManualFlagRequest(BaseModel):
    domain: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    target_url: str = Field(min_length=1)
    notes: str | None = None


class FlagDecisionRequest(BaseModel):
    decision: str
    action_type: str | None = None
    notes: str | None = None


class ActionStatusRequest(BaseModel):
    status: str
    notes: str | None = None


class OutreachStageRequest(BaseModel):
    stage: str
    notes: str | None = None
