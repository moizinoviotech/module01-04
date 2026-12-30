"""Authorized GSC row import."""
from typing import Any

from modules.module_01_keyword_research.gsc_insights.service import get_gsc_insights_service


async def data_import(**kwargs: Any) -> dict[str, Any]:
    return await get_gsc_insights_service().import_rows(
        str(kwargs.get("property_id") or ""),
        str(kwargs.get("user_id") or ""),
        list(kwargs.get("rows") or []),
        str(kwargs.get("source") or ""),
        kwargs.get("totals"),
    )
