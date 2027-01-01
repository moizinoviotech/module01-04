"""AH-I09 GSC Insights service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.metrics import ctr
from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class GscInsightsService:
    @property
    def _svc(self):
        return get_keyword_research_service()

    async def status(self, user_id: str) -> dict[str, Any]:
        return await self._svc.gsc_status(user_id)

    def calculate_ctr(self, clicks: int | None, impressions: int | None) -> dict[str, Any]:
        return ctr(clicks, impressions)

    async def analyze(self, rows: list[dict[str, Any]], totals: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self._svc.analyze_gsc_rows(rows, totals)

    async def import_rows(
        self,
        property_id: str,
        user_id: str,
        rows: list[dict[str, Any]],
        source: str,
        totals: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return await self._svc.import_gsc_rows(property_id, user_id, rows, source, totals)

    async def reports(self, property_id: str, user_id: str, **kwargs: Any) -> dict[str, Any]:
        return await self._svc.gsc_reports(property_id, user_id, **kwargs)

    async def refresh(self, property_id: str, user_id: str, start: str | None = None, end: str | None = None) -> dict[str, Any]:
        return await self._svc.refresh_gsc_metrics(property_id, user_id, start=start, end=end)


def get_gsc_insights_service() -> GscInsightsService:
    return GscInsightsService()
