"""Ranking Distribution logic for the Rank Tracker feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.metrics import ranking_distribution as build_distribution


async def ranking_distribution(**kwargs: Any) -> dict[str, Any]:
    return {"distribution": build_distribution(list(kwargs.get("positions") or []))}
