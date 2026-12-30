"""GSC Insights persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def upsert_property(user_id: str, property_url: str):
    return await get_module_repository().upsert_gsc_property(user_id, property_url, "disconnected")


async def list_properties(user_id: str):
    return await get_module_repository().list_gsc_properties(user_id)
