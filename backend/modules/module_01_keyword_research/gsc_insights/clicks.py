"""GSC click totals from imported or analyzed rows."""
from typing import Any


async def clicks(**kwargs: Any) -> dict[str, Any]:
    rows = list(kwargs.get("rows") or [])
    return {"clicks": sum(int(row.get("clicks") or 0) for row in rows), "source": "provided_gsc_rows"}
