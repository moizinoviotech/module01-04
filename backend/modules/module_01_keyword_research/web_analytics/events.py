"""First-party analytics event collection."""
from typing import Any

from modules.module_01_keyword_research.web_analytics.service import get_web_analytics_service


async def events(**kwargs: Any) -> dict[str, Any]:
    return await get_web_analytics_service().collect_event(str(kwargs.get("site_id") or ""), kwargs)
