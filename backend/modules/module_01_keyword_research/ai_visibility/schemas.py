"""AI visibility request schemas."""
from typing import Any

from pydantic import BaseModel


class AiImportRequest(BaseModel):
    source: str
    rows: list[dict[str, Any]]
