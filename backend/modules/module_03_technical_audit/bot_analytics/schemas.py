"""AH-M03 Bot Analytics request schemas."""
from typing import Any

from pydantic import BaseModel, Field


class BotRequestRow(BaseModel):
    ip: str = Field(min_length=1)
    user_agent: str = Field(default="")
    url: str = Field(default="")
    method: str | None = None
    status: int | None = None
    requested_at: str | None = None


class BotIngestRequest(BaseModel):
    rows: list[BotRequestRow] = Field(min_length=1)


class BotImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]] = Field(default_factory=list)
    log_text: str | None = None
