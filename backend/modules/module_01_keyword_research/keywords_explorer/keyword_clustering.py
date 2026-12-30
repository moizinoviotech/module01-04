"""Cluster related keywords with a configurable similarity threshold."""
from __future__ import annotations

import hashlib
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import CLUSTER_THRESHOLD, SCORE_METHOD_CLUSTER
from modules.module_01_keyword_research.keywords_explorer.related_keywords import relatedness_score
from modules.module_01_keyword_research.keywords_explorer.text_utils import content_tokens, jaccard, normalize_keyword


def _cluster_key(members: list[dict[str, Any]]) -> str:
    normalized = sorted(
        {
            normalize_keyword(item.get("normalized_keyword") or item.get("keyword"))
            for item in members
            if normalize_keyword(item.get("normalized_keyword") or item.get("keyword"))
        }
    )
    digest = hashlib.sha256("|".join(normalized).encode("utf-8")).hexdigest()[:16]
    return f"cluster_{digest}"


def _can_join(keyword: dict[str, Any], cluster: list[dict[str, Any]], threshold: float) -> tuple[bool, float]:
    scores = [relatedness_score(keyword, member) / 100.0 for member in cluster]
    if not scores:
        return False, 0.0
    average = sum(scores) / len(scores)
    shared_token = any(
        jaccard(
            content_tokens(keyword.get("normalized_keyword") or keyword.get("keyword")),
            content_tokens(member.get("normalized_keyword") or member.get("keyword")),
        )
        > 0
        for member in cluster
    )
    # Shared source pages alone are not enough: unrelated terms often appear
    # together on the same crawled document.
    if not shared_token:
        return False, average
    return average >= threshold, average


def cluster_keywords(
    keywords: list[dict[str, Any]],
    *,
    threshold: float | None = None,
) -> list[dict[str, Any]]:
    """Group related keywords. Unrelated terms stay in separate clusters."""
    cutoff = CLUSTER_THRESHOLD if threshold is None else float(threshold)
    ordered = sorted(
        keywords,
        key=lambda item: (
            -float(item.get("score") or item.get("occurrence_count") or 0),
            item.get("normalized_keyword") or "",
        ),
    )
    clusters: list[list[dict[str, Any]]] = []
    assignment_scores: list[list[float]] = []
    for keyword in ordered:
        best_index = None
        best_score = 0.0
        for index, cluster in enumerate(clusters):
            allowed, score = _can_join(keyword, cluster, cutoff)
            if allowed and score > best_score:
                best_index = index
                best_score = score
        if best_index is None:
            clusters.append([keyword])
            assignment_scores.append([1.0])
        else:
            clusters[best_index].append(keyword)
            assignment_scores[best_index].append(best_score)

    results: list[dict[str, Any]] = []
    for members, scores in zip(clusters, assignment_scores):
        label = members[0].get("keyword") or members[0].get("normalized_keyword")
        results.append(
            {
                "cluster_key": _cluster_key(members),
                "label": label,
                "method": SCORE_METHOD_CLUSTER,
                "threshold": cutoff,
                "keywords": [
                    {
                        "id": member.get("id"),
                        "keyword": member.get("keyword"),
                        "normalized_keyword": member.get("normalized_keyword"),
                        "similarity_score": round(score * 100.0, 2),
                    }
                    for member, score in zip(members, scores)
                ],
            }
        )
    results.sort(key=lambda item: item["cluster_key"])
    return results


async def keyword_clustering(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    clusters = cluster_keywords(
        list(kwargs.get("keywords") or []),
        threshold=kwargs.get("threshold"),
    )
    return {"count": len(clusters), "clusters": clusters}
