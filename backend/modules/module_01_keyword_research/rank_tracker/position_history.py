"""Position history for Rank Tracker."""
from typing import Any

from modules.module_01_keyword_research.rank_tracker.service import get_rank_tracker_service


async def position_history(**kwargs: Any) -> dict[str, Any]:
    reports = await get_rank_tracker_service().reports(
        str(kwargs.get("project_id") or ""),
        str(kwargs.get("user_id") or ""),
    )
    return {"history": reports.get("ranking_history_report") or []}
