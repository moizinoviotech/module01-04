"""Review data is not collected without an authorized Maps source."""
from typing import Any


async def reviews(**kwargs: Any) -> dict[str, Any]:
    return {
        "business_name": kwargs.get("business_name"),
        "reviews": [],
        "status": "unavailable",
        "disclaimer": "Reviews are not invented. An authorized Maps source is required.",
    }
