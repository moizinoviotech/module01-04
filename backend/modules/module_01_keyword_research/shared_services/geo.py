"""Geographic grid generation for Map Rank Tracker."""
from __future__ import annotations

import math
from typing import Any


def generate_grid(
    latitude: float,
    longitude: float,
    radius_km: float,
    grid_size: int,
) -> list[dict[str, Any]]:
    """Return an N x N grid that preserves the selected radius."""
    if grid_size < 3 or grid_size % 2 == 0:
        raise ValueError("grid_size must be an odd integer of at least 3")
    if radius_km <= 0:
        raise ValueError("radius_km must be greater than 0")
    half = grid_size // 2
    step_km = (2 * radius_km) / (grid_size - 1)
    points: list[dict[str, Any]] = []
    km_per_deg_lat = 110.574
    km_per_deg_lon = 111.320 * max(math.cos(math.radians(latitude)), 0.01)
    for row in range(grid_size):
        for col in range(grid_size):
            north_km = (half - row) * step_km
            east_km = (col - half) * step_km
            points.append(
                {
                    "row_index": row,
                    "col_index": col,
                    "latitude": round(latitude + (north_km / km_per_deg_lat), 6),
                    "longitude": round(longitude + (east_km / km_per_deg_lon), 6),
                    "radius_km": radius_km,
                }
            )
    return points
