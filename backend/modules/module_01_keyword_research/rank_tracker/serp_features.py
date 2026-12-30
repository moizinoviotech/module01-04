"""SERP features stay unavailable without an authorized ranking source."""
from typing import Any

from modules.module_01_keyword_research.shared_services.integrations import ranking_source_available


async def serp_features(**kwargs: Any) -> dict[str, Any]:
    del kwargs
    return {
        "serp_features": [],
        "status": "available" if ranking_source_available() else "unavailable",
        "disclaimer": "SERP features are stored only from authorized ranking observations.",
    }
