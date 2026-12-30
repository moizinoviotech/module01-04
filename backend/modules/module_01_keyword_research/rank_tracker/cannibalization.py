"""Cannibalization logic for the Rank Tracker feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


async def cannibalization(**kwargs: Any) -> dict[str, Any]:
    return await get_keyword_research_service().run_cannibalization(
        kwargs.get("user_id"),
        str(kwargs.get("domain") or ""),
    )
