"""Shared Module 01 request schemas."""
from pydantic import BaseModel, Field


class SessionRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)


class DomainRequest(BaseModel):
    domain: str
