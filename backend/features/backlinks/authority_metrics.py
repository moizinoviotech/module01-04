"""Authority Metrics logic for the Backlinks feature."""
from typing import Any

from modules.module_02_backlinks.authority.service import get_authority_service


async def authority_metrics(**kwargs: Any) -> dict[str, Any]:
    """Crawler authority and network graph. Not Ahrefs Authority Score."""
    domain = str(kwargs.get("domain") or kwargs.get("target") or "")
    return await get_authority_service().lookup(domain)
