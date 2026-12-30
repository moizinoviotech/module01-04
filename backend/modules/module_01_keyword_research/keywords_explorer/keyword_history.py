"""Keyword History logic for the Keywords Explorer feature."""
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.repository import get_keyword_repository


async def keyword_history(**kwargs: Any) -> dict[str, Any]:
    """Return Module 01 analysis history."""
    limit = int(kwargs.get("limit") or 50)
    items = await get_keyword_repository().list_history(limit=limit)
    return {"count": len(items), "history": items}
