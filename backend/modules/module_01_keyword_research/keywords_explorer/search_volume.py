"""Search Volume logic for the Keywords Explorer feature."""
from typing import Any


async def search_volume(**kwargs: Any) -> dict[str, Any]:
    """Search volume is unavailable without a measured external source."""
    return {
        "keyword": kwargs.get("keyword"),
        "search_volume": None,
        "cpc": None,
        "volume_status": "unavailable",
        "cpc_status": "unavailable",
        "disclaimer": "Search volume and CPC are not estimated or invented by this module.",
    }
