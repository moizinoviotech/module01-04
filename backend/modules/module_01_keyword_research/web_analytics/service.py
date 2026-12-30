"""AH-I09 Web Analytics service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class WebAnalyticsService:
    @property
    def _svc(self):
        return get_keyword_research_service()

    async def collect_event(self, site_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._svc.collect_analytics_event(site_id, payload)

    async def dashboard(self, site_id: str, user_id: str, start: str | None = None, end: str | None = None) -> dict[str, Any]:
        return await self._svc.analytics_dashboard(site_id, user_id, start=start, end=end)

    async def import_ga_rows(self, site_id: str, user_id: str, rows: list[dict[str, Any]], source: str) -> dict[str, Any]:
        return await self._svc.import_ga_rows(site_id, user_id, rows, source)


def get_web_analytics_service() -> WebAnalyticsService:
    return WebAnalyticsService()
