"""Visibility logic for the Rank Tracker feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.metrics import top_ten_coverage, weighted_visibility


async def visibility(**kwargs: Any) -> dict[str, Any]:
    """Return top-ten coverage and weighted visibility as separate metrics."""
    positions = list(kwargs.get("positions") or [])
    return {
        "top_ten_coverage": top_ten_coverage(positions),
        "weighted_visibility": weighted_visibility(positions),
    }
