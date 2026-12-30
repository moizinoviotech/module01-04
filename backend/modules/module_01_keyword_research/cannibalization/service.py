"""SE-M02 Cannibalization Report service."""
from typing import Any

from modules.module_01_keyword_research.cannibalization.analysis import detect_cannibalization
from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class CannibalizationService:
    async def run(self, user_id: str | None, domain: str) -> dict[str, Any]:
        return await get_keyword_research_service().run_cannibalization(user_id, domain)


def get_cannibalization_service() -> CannibalizationService:
    return CannibalizationService()


__all__ = ["CannibalizationService", "detect_cannibalization", "get_cannibalization_service"]
