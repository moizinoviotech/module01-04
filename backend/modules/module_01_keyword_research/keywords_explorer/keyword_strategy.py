"""Keyword Strategy logic for the Keywords Explorer feature."""
from typing import Any

from modules.module_01_keyword_research.keywords_explorer.service import get_keywords_explorer_service


async def keyword_strategy(**kwargs: Any) -> dict[str, Any]:
    """Return clusters and parent topics for saved keywords."""
    service = get_keywords_explorer_service()
    clusters = await service.list_clusters(kwargs.get("market") or "default")
    topics = await service.list_topics(kwargs.get("market") or "default")
    return {"clusters": clusters, "topics": topics}
