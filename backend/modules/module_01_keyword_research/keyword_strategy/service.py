"""SE-I03 keyword research, lists, and strategy service."""
from typing import Any

from modules.module_01_keyword_research.shared_services.service import get_keyword_research_service


class KeywordStrategyService:
    @property
    def _svc(self):
        return get_keyword_research_service()

    async def overview(self, keyword_id: str) -> dict[str, Any] | None:
        return await self._svc.overview(keyword_id)

    async def magic_tool(self, **kwargs: Any) -> dict[str, Any]:
        return await self._svc.magic_tool(**kwargs)

    async def create_list(self, user_id: str, name: str) -> dict[str, Any]:
        return await self._svc.create_list(user_id, name)

    async def list_detail(self, list_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.list_detail(list_id, user_id)

    async def export_list(self, list_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.export_list(list_id, user_id)

    async def create_strategy(self, user_id: str, name: str) -> dict[str, Any]:
        return await self._svc.create_strategy(user_id, name)

    async def strategy_detail(self, strategy_id: str, user_id: str) -> dict[str, Any]:
        return await self._svc.strategy_detail(strategy_id, user_id)


def get_keyword_strategy_service() -> KeywordStrategyService:
    return KeywordStrategyService()
