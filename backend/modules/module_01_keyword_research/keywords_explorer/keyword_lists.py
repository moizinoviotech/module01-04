"""Keyword Lists logic for the Keywords Explorer feature."""
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.service import get_keywords_explorer_service


async def keyword_lists(**kwargs: Any) -> dict[str, Any]:
    """Return saved keywords as a managed list."""
    return await get_keywords_explorer_service().list_keywords(**kwargs)
