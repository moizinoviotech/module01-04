"""Aggregate Module 01 routers without changing public API paths."""
from fastapi import APIRouter

from modules.module_01_keyword_research.ai_visibility.routes import router as ai_router
from modules.module_01_keyword_research.cannibalization.routes import router as cannibal_router
from modules.module_01_keyword_research.gsc_insights.api import router as gsc_api_router
from modules.module_01_keyword_research.gsc_insights.routes import router as gsc_health_router
from modules.module_01_keyword_research.keyword_strategy.routes import router as strategy_router
from modules.module_01_keyword_research.keywords_explorer.routes import module_router as keywords_router
from modules.module_01_keyword_research.keywords_explorer.routes import router as keywords_health_router
from modules.module_01_keyword_research.map_rank_tracker.api import router as map_api_router
from modules.module_01_keyword_research.map_rank_tracker.routes import router as local_seo_health_router
from modules.module_01_keyword_research.personal_keyword_difficulty.routes import router as personal_kd_router
from modules.module_01_keyword_research.rank_tracker.api import router as rank_api_router
from modules.module_01_keyword_research.rank_tracker.routes import router as rank_health_router
from modules.module_01_keyword_research.routes.serp import router as serp_router
from modules.module_01_keyword_research.routes.session import router as session_router
from modules.module_01_keyword_research.web_analytics.api import router as analytics_api_router
from modules.module_01_keyword_research.web_analytics.routes import router as analytics_health_router


def get_module_01_routers() -> list[APIRouter]:
    """Return every Module 01 router in registration order."""
    return [
        keywords_health_router,
        keywords_router,
        serp_router,
        session_router,
        strategy_router,
        rank_api_router,
        rank_health_router,
        gsc_api_router,
        gsc_health_router,
        analytics_api_router,
        analytics_health_router,
        personal_kd_router,
        cannibal_router,
        map_api_router,
        local_seo_health_router,
        ai_router,
    ]
