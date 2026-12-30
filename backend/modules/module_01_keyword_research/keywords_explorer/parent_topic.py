"""Generate representative parent topics for keyword clusters."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.constants import SCORE_METHOD_PARENT
from modules.module_01_keyword_research.keywords_explorer.text_utils import content_tokens, normalize_keyword


def generate_parent_topic(cluster: dict[str, Any]) -> dict[str, Any]:
    """Choose a parent topic from common terms, frequency, and relevance."""
    members = cluster.get("keywords") or []
    token_counts: Counter[str] = Counter()
    keyword_counts: Counter[str] = Counter()
    for member in members:
        text = member.get("normalized_keyword") or member.get("keyword") or ""
        keyword_counts[normalize_keyword(text)] += 1
        token_counts.update(content_tokens(text))
    common_tokens = [token for token, count in token_counts.most_common() if count >= 2]
    if common_tokens:
        topic = " ".join(common_tokens[:4])
    elif members:
        ranked = sorted(
            members,
            key=lambda item: (
                -float(item.get("similarity_score") or 0),
                len(str(item.get("normalized_keyword") or item.get("keyword") or "")),
            ),
        )
        topic = ranked[0].get("keyword") or ranked[0].get("normalized_keyword") or cluster.get("label")
    else:
        topic = cluster.get("label") or "untitled"
    return {
        "cluster_key": cluster.get("cluster_key"),
        "topic": topic,
        "method": SCORE_METHOD_PARENT,
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


def generate_parent_topics(clusters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Generate one parent topic per cluster."""
    return [generate_parent_topic(cluster) for cluster in clusters]


async def parent_topic(**kwargs: Any) -> dict[str, Any]:
    """Compatibility wrapper used by the existing feature module name."""
    cluster = kwargs.get("cluster") or {"keywords": kwargs.get("keywords") or []}
    return generate_parent_topic(cluster)
