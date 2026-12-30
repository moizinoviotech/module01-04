"""SE-I04 AI Search Visibility service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class AiVisibilityService:
    async def status(self, user_id: str) -> dict[str, Any]:
        return await get_keyword_research_service().ai_visibility(user_id)

    async def import_mentions(self, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        return await get_keyword_research_service().import_ai_mentions(user_id, rows, source)


def get_ai_visibility_service() -> AiVisibilityService:
    return AiVisibilityService()
