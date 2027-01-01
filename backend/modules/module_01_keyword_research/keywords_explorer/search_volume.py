"""Search Volume logic for the Keywords Explorer feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.dataforseo_keywords import (
    dataforseo_configured,
    dataforseo_keyword_metrics_lookup,
)
from modules.module_01_keyword_research.shared_services.google_ads import (
    google_ads_configured,
    keyword_metrics_lookup,
)


async def search_volume(**kwargs: Any) -> dict[str, Any]:
    """Return measured search volume/CPC only. Never invent values."""
    keyword = kwargs.get("keyword")
    market = kwargs.get("market")
    empty = {
        "keyword": keyword,
        "search_volume": None,
        "cpc": None,
        "volume_status": "unavailable",
        "cpc_status": "unavailable",
        "disclaimer": "Search volume and CPC are not estimated or invented by this module.",
    }
    if not keyword:
        return empty
    lookup: dict[str, Any] = {}
    if google_ads_configured():
        lookup = await keyword_metrics_lookup([str(keyword)])
    elif dataforseo_configured():
        lookup = await dataforseo_keyword_metrics_lookup([str(keyword)], market=market)
    items = lookup.get("items") or []
    item = items[0] if items else {}
    volume = item.get("search_volume")
    cpc = item.get("cpc")
    if volume is None and cpc is None:
        return empty
    return {
        "keyword": keyword,
        "search_volume": volume,
        "cpc": cpc,
        "volume_status": "available" if volume is not None else "unavailable",
        "cpc_status": "available" if cpc is not None else "unavailable",
        "provider": lookup.get("provider"),
        "disclaimer": lookup.get("disclaimer") or empty["disclaimer"],
    }
