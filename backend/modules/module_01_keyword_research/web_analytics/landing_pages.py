"""First-party landing page breakdown."""
from typing import Any

from modules.module_01_keyword_research.web_analytics.service import get_web_analytics_service


async def landing_pages(**kwargs: Any) -> dict[str, Any]:
    dashboard = await get_web_analytics_service().dashboard(
        str(kwargs.get("site_id") or ""),
        str(kwargs.get("user_id") or ""),
        start=kwargs.get("start"),
        end=kwargs.get("end"),
    )
    return {"landing_pages": dashboard.get("landing_pages"), "source": dashboard.get("source")}
