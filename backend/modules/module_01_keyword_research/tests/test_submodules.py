"""Sub-module smoke tests for Module 01 packages."""
from modules.module_01_keyword_research.ai_visibility.service import get_ai_visibility_service
from modules.module_01_keyword_research.cannibalization.analysis import detect_cannibalization
from modules.module_01_keyword_research.gsc_insights.ctr import ctr
from modules.module_01_keyword_research.keyword_strategy.service import get_keyword_strategy_service
from modules.module_01_keyword_research.keywords_explorer.service import get_keywords_explorer_service
from modules.module_01_keyword_research.map_rank_tracker.service import get_map_rank_service
from modules.module_01_keyword_research.personal_keyword_difficulty.analysis import calculate_personal_kd
from modules.module_01_keyword_research.rank_tracker.service import get_rank_tracker_service
from modules.module_01_keyword_research.shared_services.crawler_adapter import get_crawler_adapter
from modules.module_01_keyword_research.web_analytics.service import get_web_analytics_service


def test_submodule_entrypoints_exist():
    assert get_keywords_explorer_service()
    assert get_rank_tracker_service()
    assert get_keyword_strategy_service()
    assert get_map_rank_service()
    assert get_web_analytics_service()
    assert get_ai_visibility_service()
    assert get_crawler_adapter()
    assert callable(calculate_personal_kd)
    assert callable(detect_cannibalization)


def test_gsc_ctr_helper_uses_shared_formula():
    import asyncio

    result = asyncio.run(ctr(clicks=10, impressions=200))
    assert result["ctr"] == 5.0
