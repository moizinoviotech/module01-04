"""GSC impression totals from imported or analyzed rows."""
from typing import Any


async def impressions(**kwargs: Any) -> dict[str, Any]:
    rows = list(kwargs.get("rows") or [])
    return {
        "impressions": sum(int(row.get("impressions") or 0) for row in rows),
        "source": "provided_gsc_rows",
    }
