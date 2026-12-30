"""Cannibalization request schemas."""
from pydantic import BaseModel

from modules.module_01_keyword_research.schemas.common import DomainRequest


class CannibalReviewRequest(BaseModel):
    review_status: str
    notes: str | None = None


__all__ = ["CannibalReviewRequest", "DomainRequest"]
