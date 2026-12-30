"""Competitor tracking for Rank Tracker."""
from typing import Any

from modules.module_01_keyword_research.rank_tracker.service import get_rank_tracker_service


async def competitor_tracking(**kwargs: Any) -> dict[str, Any]:
    return await get_rank_tracker_service().add_competitor(
        str(kwargs.get("project_id") or ""),
        str(kwargs.get("user_id") or ""),
        str(kwargs.get("domain") or ""),
    )
