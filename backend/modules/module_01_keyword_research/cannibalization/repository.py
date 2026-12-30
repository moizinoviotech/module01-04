"""Cannibalization persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def list_cases(domain: str | None, user_id: str):
    return await get_module_repository().list_cannibal_cases(domain, user_id)


async def get_case(case_id: str):
    return await get_module_repository().get_cannibal_case(case_id)


async def list_urls(case_id: str):
    return await get_module_repository().list_cannibal_urls(case_id)


async def list_history(case_id: str):
    return await get_module_repository().list_cannibal_history(case_id)


async def update_case(case_id: str, **fields):
    return await get_module_repository().update_cannibal_case(case_id, **fields)
