"""SE-M01 Personal Keyword Difficulty service."""
from typing import Any

from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class PersonalKeywordDifficultyService:
    async def calculate(self, user_id: str | None, domain: str, keyword: str) -> dict[str, Any]:
        return await get_keyword_research_service().personal_kd(user_id, domain, keyword)


def get_personal_kd_service() -> PersonalKeywordDifficultyService:
    return PersonalKeywordDifficultyService()


__all__ = ["PersonalKeywordDifficultyService", "calculate_personal_kd", "get_personal_kd_service"]
