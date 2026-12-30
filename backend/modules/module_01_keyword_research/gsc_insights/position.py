"""GSC average position from imported or analyzed rows."""
from typing import Any


async def position(**kwargs: Any) -> dict[str, Any]:
    rows = [row for row in list(kwargs.get("rows") or []) if row.get("position") is not None]
    if not rows:
        return {"position": None, "position_status": "unavailable", "source": "provided_gsc_rows"}
    total_impressions = sum(int(row.get("impressions") or 0) for row in rows)
    if total_impressions <= 0:
        average = sum(float(row.get("position") or 0) for row in rows) / len(rows)
    else:
        average = sum(float(row.get("position") or 0) * int(row.get("impressions") or 0) for row in rows) / total_impressions
    return {"position": round(average, 2), "position_status": "observed", "source": "provided_gsc_rows"}
