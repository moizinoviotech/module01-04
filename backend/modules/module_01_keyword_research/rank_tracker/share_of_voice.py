"""Share Of Voice logic for the Rank Tracker feature."""
from typing import Any

from modules.module_01_keyword_research.shared_services.metrics import share_of_voice as calculate_share


async def share_of_voice(**kwargs: Any) -> dict[str, Any]:
    return calculate_share(kwargs.get("domain_positions") or {})
