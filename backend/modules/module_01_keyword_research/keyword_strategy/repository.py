"""Keyword list and strategy persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def list_lists(user_id: str):
    return await get_module_repository().list_lists(user_id)


async def get_list(list_id: str):
    return await get_module_repository().get_list(list_id)


async def rename_list(list_id: str, name: str):
    return await get_module_repository().rename_list(list_id, name)


async def add_list_item(list_id: str, keyword_id: str):
    return await get_module_repository().add_list_item(list_id, keyword_id)


async def remove_list_item(list_id: str, keyword_id: str):
    return await get_module_repository().remove_list_item(list_id, keyword_id)


async def list_strategies(user_id: str):
    return await get_module_repository().list_strategies(user_id)


async def list_strategy_clusters(strategy_id: str):
    return await get_module_repository().list_strategy_clusters(strategy_id)


async def add_strategy_cluster(**fields):
    return await get_module_repository().add_strategy_cluster(**fields)


async def add_strategy_item(**fields):
    return await get_module_repository().add_strategy_item(**fields)


async def move_strategy_item(keyword_id: str, from_cluster_id: str, to_cluster_id: str):
    return await get_module_repository().move_strategy_item(keyword_id, from_cluster_id, to_cluster_id)
