"""Documented internal calculations for Module 01.

These formulas never invent search volume, CPC, rankings, or SERP rows.
"""
from __future__ import annotations

from typing import Any

# Weighted visibility uses a position curve. Rank 1 contributes 1.00 and
# the weight declines through the top 20. Unranked or unavailable positions
# contribute 0. This is not the same metric as top-ten coverage.
POSITION_WEIGHTS = {
    1: 1.00,
    2: 0.90,
    3: 0.80,
    4: 0.70,
    5: 0.60,
    6: 0.50,
    7: 0.40,
    8: 0.30,
    9: 0.20,
    10: 0.10,
    11: 0.08,
    12: 0.07,
    13: 0.06,
    14: 0.05,
    15: 0.04,
    16: 0.03,
    17: 0.03,
    18: 0.02,
    19: 0.02,
    20: 0.01,
}


def ctr(clicks: int | float | None, impressions: int | float | None) -> dict[str, Any]:
    """CTR = (Clicks / Impressions) × 100."""
    if clicks is None or impressions is None:
        return {
            "ctr": None,
            "ctr_status": "unavailable",
            "formula": "CTR = (Clicks / Impressions) × 100",
        }
    if impressions <= 0:
        return {
            "ctr": None,
            "ctr_status": "unavailable",
            "reason": "impressions_must_be_positive",
            "formula": "CTR = (Clicks / Impressions) × 100",
        }
    value = round((float(clicks) / float(impressions)) * 100.0, 4)
    return {
        "clicks": clicks,
        "impressions": impressions,
        "ctr": value,
        "ctr_status": "calculated",
        "formula": "CTR = (Clicks / Impressions) × 100",
    }


def top_ten_coverage(positions: list[int | None]) -> dict[str, Any]:
    """Top-ten coverage = keywords ranking in positions 1–10 / tracked keywords."""
    total = len(positions)
    ranked = [pos for pos in positions if pos is not None and 1 <= int(pos) <= 10]
    coverage = round((len(ranked) / total) * 100.0, 2) if total else None
    return {
        "tracked_keywords": total,
        "top_ten_keywords": len(ranked),
        "top_ten_coverage": coverage,
        "formula": "Top-ten coverage = (Keywords ranking in positions 1–10 / Total tracked keywords) × 100",
        "metric_label": "top_ten_coverage",
    }


def position_weight(position: int | None) -> float:
    if position is None:
        return 0.0
    return float(POSITION_WEIGHTS.get(int(position), 0.0))


def weighted_visibility(positions: list[int | None]) -> dict[str, Any]:
    """Weighted visibility from actual ranking positions. Not top-ten coverage."""
    total = len(positions)
    score = None
    if total:
        score = round((sum(position_weight(pos) for pos in positions) / total) * 100.0, 2)
    return {
        "tracked_keywords": total,
        "weighted_visibility": score,
        "formula": "Weighted visibility = (sum of position weights / tracked keywords) × 100",
        "weights": POSITION_WEIGHTS,
        "metric_label": "weighted_visibility",
        "disclaimer": "Weighted visibility is an internal ranking-weight score, not top-ten coverage.",
    }


def ranking_distribution(positions: list[int | None]) -> dict[str, int]:
    buckets = {
        "1-3": 0,
        "4-10": 0,
        "11-20": 0,
        "21-50": 0,
        "51-100": 0,
        "unranked_or_unavailable": 0,
    }
    for position in positions:
        if position is None:
            buckets["unranked_or_unavailable"] += 1
            continue
        try:
            value = int(position)
        except (TypeError, ValueError):
            buckets["unranked_or_unavailable"] += 1
            continue
        if value < 1:
            buckets["unranked_or_unavailable"] += 1
        elif value <= 3:
            buckets["1-3"] += 1
        elif value <= 10:
            buckets["4-10"] += 1
        elif value <= 20:
            buckets["11-20"] += 1
        elif value <= 50:
            buckets["21-50"] += 1
        elif value <= 100:
            buckets["51-100"] += 1
        else:
            buckets["unranked_or_unavailable"] += 1
    return buckets


def share_of_voice(
    domain_positions: dict[str, list[int | None]],
) -> dict[str, Any]:
    """Share of voice uses each domain's weighted visibility."""
    scores = {
        domain: weighted_visibility(positions)["weighted_visibility"] or 0.0
        for domain, positions in domain_positions.items()
    }
    total = sum(scores.values())
    shares = {
        domain: round((score / total) * 100.0, 2) if total else None
        for domain, score in scores.items()
    }
    return {
        "scores": scores,
        "share_of_voice": shares,
        "formula": "Share of voice = domain weighted visibility / sum of compared domains' weighted visibility × 100",
        "metric_label": "share_of_voice",
    }


def weighted_average_position(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Impression-weighted average position. Missing positions stay unavailable."""
    weighted = 0.0
    impressions_total = 0.0
    observed = 0
    for row in rows:
        position = row.get("position")
        impressions = row.get("impressions")
        if position is None or impressions is None:
            continue
        try:
            pos = float(position)
            impr = float(impressions)
        except (TypeError, ValueError):
            continue
        if impr <= 0 or pos <= 0:
            continue
        weighted += pos * impr
        impressions_total += impr
        observed += 1
    if not observed or impressions_total <= 0:
        return {
            "average_position": None,
            "average_position_status": "unavailable",
            "formula": "Average position = sum(position × impressions) / sum(impressions)",
        }
    return {
        "average_position": round(weighted / impressions_total, 2),
        "average_position_status": "calculated",
        "formula": "Average position = sum(position × impressions) / sum(impressions)",
    }


def hidden_query_gap(
    total_clicks: int | None,
    total_impressions: int | None,
    visible_clicks: int,
    visible_impressions: int,
) -> dict[str, Any]:
    """Visible GSC query rows may not add up to property totals."""
    hidden_clicks = None if total_clicks is None else max(total_clicks - visible_clicks, 0)
    hidden_impressions = (
        None if total_impressions is None else max(total_impressions - visible_impressions, 0)
    )
    return {
        "total_clicks": total_clicks,
        "total_impressions": total_impressions,
        "visible_query_clicks": visible_clicks,
        "visible_query_impressions": visible_impressions,
        "hidden_or_anonymized_clicks": hidden_clicks,
        "hidden_or_anonymized_impressions": hidden_impressions,
        "note": (
            "Google may hide queries for privacy. Hidden queries are not treated as zero. "
            "Visible query rows may not add up to total clicks or impressions."
        ),
    }


def alert_side(position: int | None, threshold: int) -> str | None:
    """Return which side of the ranking threshold a position occupies."""
    if position is None:
        return None
    return "better_or_equal" if position <= threshold else "worse"
