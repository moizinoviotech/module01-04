"""Architecture tests for Module 01 separation and shared infrastructure."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1] / "backend"
SHARED = BACKEND / "shared"
MODULE_01 = BACKEND / "modules" / "module_01_keyword_research"
MODULE_02 = BACKEND / "modules" / "module_02_backlinks"
OLD_FEATURE_DIRS = [
    BACKEND / "features" / "keywords_explorer",
    BACKEND / "features" / "keyword_research",
    BACKEND / "features" / "rank_tracker",
    BACKEND / "features" / "gsc_insights",
    BACKEND / "features" / "web_analytics",
    BACKEND / "features" / "local_seo",
]


def _python_files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*.py") if path.is_file()]


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_module_01_package_layout():
    required = [
        "keywords_explorer",
        "rank_tracker",
        "gsc_insights",
        "web_analytics",
        "personal_keyword_difficulty",
        "cannibalization",
        "map_rank_tracker",
        "keyword_strategy",
        "ai_visibility",
        "shared_services",
        "routes",
        "schemas",
        "tests",
    ]
    assert MODULE_01.is_dir()
    for name in required:
        assert (MODULE_01 / name).is_dir(), name
    assert (BACKEND / "shared" / "crawler").is_dir()
    assert (BACKEND / "modules" / "__init__.py").is_file()


def test_module_02_package_layout():
    required = [
        "dr_ur",
        "routes",
    ]
    assert MODULE_02.is_dir()
    for name in required:
        assert (MODULE_02 / name).is_dir(), name
    for filename in ("routes.py", "service.py", "repository.py", "schemas.py", "ratings.py"):
        assert (MODULE_02 / "dr_ur" / filename).is_file(), filename
        assert not (MODULE_02 / filename).is_file(), filename


def test_no_module_01_implementation_in_shared():
    forbidden_tokens = (
        "keyword_research",
        "keywords_explorer",
        "module_01",
        "personal_kd",
        "cannibalization",
        "map_rank",
    )
    for path in _python_files(SHARED):
        text = path.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in text, f"{path} contains Module 01 token {token}"
        for imported in _imports(path):
            assert not imported.startswith("modules."), f"{path} imports {imported}"
            assert not imported.startswith("features.keywords_explorer")
            assert not imported.startswith("features.keyword_research")


def test_module_01_does_not_import_legacy_feature_paths():
    for path in _python_files(MODULE_01):
        for imported in _imports(path):
            assert not imported.startswith("features.keywords_explorer")
            assert not imported.startswith("features.keyword_research")
            assert not imported.startswith("features.rank_tracker")
            assert not imported.startswith("features.gsc_insights")
            assert not imported.startswith("features.web_analytics")
            assert not imported.startswith("features.local_seo")


def test_crawler_does_not_depend_on_module_01():
    crawler_root = SHARED / "crawler"
    for path in _python_files(crawler_root):
        for imported in _imports(path):
            assert "module_01" not in imported
            assert "keywords_explorer" not in imported
            assert "keyword_research" not in imported


def test_module_01_imports_and_no_circular_import():
    modules = [
        "modules.module_01_keyword_research",
        "modules.module_01_keyword_research.routes",
        "modules.module_01_keyword_research.shared_services.service",
        "modules.module_01_keyword_research.shared_services.crawler_adapter",
        "modules.module_01_keyword_research.keywords_explorer.service",
        "modules.module_01_keyword_research.rank_tracker.service",
        "modules.module_01_keyword_research.gsc_insights.service",
        "modules.module_01_keyword_research.web_analytics.service",
        "modules.module_01_keyword_research.personal_keyword_difficulty.service",
        "modules.module_01_keyword_research.cannibalization.service",
        "modules.module_01_keyword_research.map_rank_tracker.service",
        "modules.module_01_keyword_research.keyword_strategy.service",
        "modules.module_01_keyword_research.ai_visibility.service",
        "modules.module_02_backlinks",
        "modules.module_02_backlinks.routes",
        "modules.module_02_backlinks.dr_ur.service",
        "modules.module_02_backlinks.dr_ur.routes",
        "modules.module_02_backlinks.shared.discover_backlinks",
        "modules.module_02_backlinks.shared.discover_mentions",
        "modules.module_02_backlinks.ahrefs.routes",
        "modules.module_02_backlinks.authority.routes",
        "modules.module_02_backlinks.authority.service",
        "shared.crawler.store",
        "main",
    ]
    for name in modules:
        importlib.import_module(name)


def test_fastapi_starts_and_registers_module_01_and_crawler_routes():
    from main import app

    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    paths = set(app.openapi().get("paths", {}))
    expected = {
        "/api/module-01/session",
        "/api/module-01/keywords",
        "/api/module-01/rank-tracker/projects",
        "/api/module-01/gsc/status",
        "/api/module-01/gsc/properties/{property_id}/refresh",
        "/api/module-01/analytics/sites",
        "/api/module-01/personal-kd",
        "/api/module-01/cannibalization",
        "/api/module-01/map-rank/projects",
        "/api/module-01/ai-visibility",
        "/api/module-01/magic-tool",
        "/api/module-01/keywords/metrics/refresh-dataforseo",
        "/api/module-02/health",
        "/api/module-02/dr-ur",
        "/api/module-02/dr-ur/compare",
        "/api/module-02/dr-ur/history",
        "/api/module-02/dr-ur/crawl",
        "/api/module-02/ahrefs/status",
        "/api/module-02/ahrefs/domain-rating",
        "/api/module-02/ahrefs/url-rating",
        "/api/module-02/ahrefs/backlinks",
        "/api/module-02/ahrefs/backlinks-stats",
        "/api/module-02/ahrefs/referring-domains",
        "/api/module-02/ahrefs/refresh",
        "/api/module-02/authority",
        "/api/module-02/authority/crawl",
        "/api/v1/backlinks/health",
        "/api/v1/keywords-explorer/health",
        "/api/v1/rank-tracker/health",
        "/api/v1/gsc-insights/health",
        "/api/v1/web-analytics/health",
        "/api/v1/local-seo/health",
    }
    missing = expected - paths
    assert not missing, missing
    assert any(path.startswith("/api/crawler/global") for path in paths)
    for health_path in [
        "/api/v1/keywords-explorer/health",
        "/api/v1/rank-tracker/health",
        "/api/v1/gsc-insights/health",
        "/api/v1/web-analytics/health",
        "/api/v1/local-seo/health",
        "/api/module-02/health",
        "/api/v1/backlinks/health",
    ]:
        response = client.get(health_path)
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_old_module_01_feature_packages_are_not_registered():
    source = (BACKEND / "main.py").read_text(encoding="utf-8")
    assert "features.keywords_explorer" not in source
    assert "features.keyword_research" not in source
    assert "features.rank_tracker" not in source
    assert "features.gsc_insights" not in source
    assert "features.web_analytics" not in source
    assert "features.local_seo" not in source
    assert "modules.module_01_keyword_research" in source
    assert "modules.module_02_backlinks" in source
    for path in OLD_FEATURE_DIRS:
        assert not path.exists(), path
