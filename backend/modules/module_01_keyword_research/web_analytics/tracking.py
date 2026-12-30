"""First-party tracking availability."""
from typing import Any


async def tracking(**kwargs: Any) -> dict[str, Any]:
    return {
        "site_id": kwargs.get("site_id"),
        "status": "collecting",
        "source": "first_party",
        "ga_status": "disconnected",
    }
