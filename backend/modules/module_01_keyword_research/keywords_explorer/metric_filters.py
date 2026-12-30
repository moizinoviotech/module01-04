"""Numeric keyword metric filters that keep NULL values unavailable by default."""
from __future__ import annotations

from typing import Any


def stored_metric(record: dict[str, Any], field: str) -> Any:
    metrics = record.get("metrics") or {}
    if metrics.get(field) is not None:
        return metrics.get(field)
    return record.get(field)


def numeric_matches(
    value: Any,
    minimum: float | None,
    maximum: float | None,
    *,
    treat_null_as_zero: bool = False,
) -> bool:
    if minimum is None and maximum is None:
        return True
    if value is None:
        if not treat_null_as_zero:
            return False
        value = 0
    number = float(value)
    if minimum is not None and number < float(minimum):
        return False
    if maximum is not None and number > float(maximum):
        return False
    return True


def matches_metric_filters(record: dict[str, Any], filters: dict[str, Any]) -> bool:
    treat_null_as_zero = bool(filters.get("treat_null_as_zero"))
    if filters.get("min_difficulty") is not None or filters.get("max_difficulty") is not None:
        difficulty = stored_metric(record, "difficulty")
        if not numeric_matches(
            difficulty,
            filters.get("min_difficulty"),
            filters.get("max_difficulty"),
            treat_null_as_zero=False,
        ):
            return False
    if not numeric_matches(
        stored_metric(record, "search_volume"),
        filters.get("min_volume"),
        filters.get("max_volume"),
        treat_null_as_zero=treat_null_as_zero,
    ):
        return False
    if not numeric_matches(
        stored_metric(record, "cpc"),
        filters.get("min_cpc"),
        filters.get("max_cpc"),
        treat_null_as_zero=treat_null_as_zero,
    ):
        return False
    return True
