"""Web Analytics persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def create_site(user_id: str, name: str, domain: str):
    return await get_module_repository().create_analytics_site(user_id=user_id, name=name, domain=domain)


async def list_sites(user_id: str):
    return await get_module_repository().list_analytics_sites(user_id)


async def get_site(site_id: str):
    return await get_module_repository().get_analytics_site(site_id)


async def create_funnel(site_id: str, name: str, steps: list[str]):
    return await get_module_repository().create_funnel(site_id=site_id, name=name, steps=steps)
