"""Local visibility stays unavailable without Maps rankings."""
from typing import Any

from modules.module_01_keyword_research.map_rank_tracker.service import get_map_rank_service


async def local_visibility(**kwargs: Any) -> dict[str, Any]:
    detail = await get_map_rank_service().detail(
        str(kwargs.get("project_id") or ""),
        str(kwargs.get("user_id") or ""),
        keyword=kwargs.get("keyword"),
        tracked_on=kwargs.get("tracked_on"),
    )
    cells = detail.get("cells") or []
    ranked = [cell for cell in cells if cell.get("position") is not None]
    return {
        "ranked_cells": len(ranked),
        "total_cells": len(cells),
        "status": "observed" if ranked else "unavailable",
        "disclaimer": "Local visibility uses stored Maps observations only. Missing cells stay unavailable.",
    }
