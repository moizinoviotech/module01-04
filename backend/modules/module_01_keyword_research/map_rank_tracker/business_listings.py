"""Business listing data is not collected without an authorized Maps source."""
from typing import Any


async def business_listings(**kwargs: Any) -> dict[str, Any]:
    return {
        "business_name": kwargs.get("business_name"),
        "listings": [],
        "status": "unavailable",
        "disclaimer": "Business listings are not invented. An authorized Maps source is required.",
    }
