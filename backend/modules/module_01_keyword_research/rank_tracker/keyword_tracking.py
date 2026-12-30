"""Keyword tracking for Rank Tracker."""
from typing import Any

from modules.module_01_keyword_research.rank_tracker.service import get_rank_tracker_service


async def keyword_tracking(**kwargs: Any) -> dict[str, Any]:
    return await get_rank_tracker_service().add_keyword(
        str(kwargs.get("project_id") or ""),
        str(kwargs.get("user_id") or ""),
        {"keyword": kwargs.get("keyword"), "tags": kwargs.get("tags") or [], "group_name": kwargs.get("group_name")},
    )
