"""Rank Tracker persistence wrappers over Module 01 shared tables."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


async def list_projects(user_id: str):
    return await get_module_repository().list_rank_projects(user_id)


async def list_keywords(project_id: str):
    return await get_module_repository().list_tracked_keywords(project_id)


async def list_competitors(project_id: str):
    return await get_module_repository().list_competitors(project_id)


async def list_alerts(project_id: str):
    repo = get_module_repository()
    return {"alerts": await repo.list_alerts(project_id), "events": await repo.list_alert_events(project_id)}
