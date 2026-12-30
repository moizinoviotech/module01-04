"""CTR logic for the Gsc Insights feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.metrics import ctr as calculate_ctr


async def ctr(**kwargs: Any) -> dict[str, Any]:
    """Calculate CTR from supplied clicks and impressions."""
    return calculate_ctr(kwargs.get("clicks"), kwargs.get("impressions"))
