"""SE-M07 Map Rank Tracker service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class MapRankTrackerService:
    @property
    def _svc(self):
        return get_keyword_research_service()

    async def create_project(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._svc.create_map_project(user_id, payload)

    async def detail(
        self,
        project_id: str,
        user_id: str,
        keyword: str | None = None,
        tracked_on: str | None = None,
    ) -> dict[str, Any]:
        return await self._svc.map_detail(project_id, user_id, keyword=keyword, tracked_on=tracked_on)

    async def import_rankings(self, project_id: str, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        return await self._svc.import_map_rankings(project_id, user_id, rows, source)

    async def check(self, project_id: str, user_id: str, keyword: str | None = None) -> dict[str, Any]:
        return await self._svc.check_map_rankings(project_id, user_id, keyword=keyword)

    async def compare(self, project_id: str, user_id: str, date_a: str, date_b: str, keyword: str | None = None) -> dict[str, Any]:
        return await self._svc.compare_map_dates(project_id, user_id, date_a, date_b, keyword)


def get_map_rank_service() -> MapRankTrackerService:
    return MapRankTrackerService()
