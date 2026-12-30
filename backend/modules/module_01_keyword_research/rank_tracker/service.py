"""AH-I04 / SE-I04 rank tracking service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class RankTrackerService:
    """Own rank-tracker workflows while reusing Module 01 shared services."""

    @property
    def _svc(self):
        return get_keyword_research_service()

    async def create_project(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._svc.create_rank_project(user_id, payload)

    async def require_project(self, project_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.require_project(project_id, user_id)

    async def add_keyword(self, project_id: str, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._svc.add_tracked_keyword(project_id, user_id, payload)

    async def add_competitor(self, project_id: str, user_id: str, domain: str) -> dict[str, Any]:
        return await self._svc.add_competitor(project_id, user_id, domain)

    async def check_rankings(self, project_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.check_rankings(project_id, user_id)

    async def import_rankings(self, project_id: str, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        return await self._svc.import_rankings(project_id, user_id, rows, source)

    async def reports(self, project_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.ranking_reports(project_id, user_id)

    async def create_alert(
        self,
        project_id: str,
        user_id: str,
        threshold: int,
        tracked_keyword_id: str | None,
    ) -> dict[str, Any]:
        return await self._svc.create_alert(project_id, user_id, threshold, tracked_keyword_id)


def get_rank_tracker_service() -> RankTrackerService:
    return RankTrackerService()
