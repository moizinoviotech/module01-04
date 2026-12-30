"""Map rank cells from stored observations."""
from typing import Any

from modules.module_01_keyword_research.map_rank_tracker.service import get_map_rank_service


async def local_rankings(**kwargs: Any) -> dict[str, Any]:
    return await get_map_rank_service().detail(
        str(kwargs.get("project_id") or ""),
        str(kwargs.get("user_id") or ""),
        keyword=kwargs.get("keyword"),
        tracked_on=kwargs.get("tracked_on"),
    )
