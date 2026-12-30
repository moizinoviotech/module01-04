"""Map Rank Tracker persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def list_projects(user_id: str):
    return await get_module_repository().list_map_projects(user_id)
