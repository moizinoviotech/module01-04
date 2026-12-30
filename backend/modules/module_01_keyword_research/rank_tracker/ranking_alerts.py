"""Ranking alerts for Rank Tracker."""
from typing import Any

from modules.module_01_keyword_research.rank_tracker.repository import list_alerts
from modules.module_01_keyword_research.rank_tracker.service import get_rank_tracker_service


async def ranking_alerts(**kwargs: Any) -> dict[str, Any]:
    project_id = str(kwargs.get("project_id") or "")
    user_id = str(kwargs.get("user_id") or "")
    await get_rank_tracker_service().require_project(project_id, user_id)
    return await list_alerts(project_id)
