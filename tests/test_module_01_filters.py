"""SE-I03 Magic Tool and keyword list filters, including NULL metrics."""
from __future__ import annotations

import pytest

from modules.module_01_keyword_research.keywords_explorer.metric_filters import matches_metric_filters, numeric_matches
from modules.module_01_keyword_research.keywords_explorer.repository import get_keyword_repository, reset_keyword_repository
from modules.module_01_keyword_research.keywords_explorer.service import reset_keywords_explorer_service
from modules.module_01_keyword_research.shared_services.repository import reset_module_repository
from modules.module_01_keyword_research.shared_services.service import reset_keyword_research_service
from shared.crawler.store import reset_store


@pytest.fixture(autouse=True)
def isolated_filters():
    reset_store()
    reset_keyword_repository()
    reset_keywords_explorer_service()
    reset_module_repository()
    reset_keyword_research_service()
    yield


def _save(client, keyword: str, market: str = "default") -> dict:
    response = client.post("/api/module-01/keywords", json={"keyword": keyword, "market": market})
    assert response.status_code == 200
    return response.json()


def _set_metrics(keyword_id: str, *, volume=None, cpc=None, difficulty=None, intent: str | None = None) -> None:
    repo = get_keyword_repository()
    record = repo.keywords[str(keyword_id)]
    record["search_volume"] = volume
    record["cpc"] = cpc
    if difficulty is not None:
        metrics = repo.metrics.get(str(keyword_id)) or {"keyword_id": str(keyword_id)}
        metrics["difficulty"] = difficulty
        repo.metrics[str(keyword_id)] = metrics
    if intent is not None:
        current = repo.intents.get(str(keyword_id)) or {"keyword_id": str(keyword_id)}
        current["intent"] = intent
        repo.intents[str(keyword_id)] = current


def test_null_numeric_filter_excludes_missing_values_by_default():
    assert numeric_matches(None, 10, None) is False
    assert numeric_matches(None, 10, None, treat_null_as_zero=True) is False
    assert numeric_matches(None, None, 0, treat_null_as_zero=True) is True
    assert numeric_matches(0, 1, None, treat_null_as_zero=True) is False
    assert matches_metric_filters({"search_volume": None, "cpc": None}, {"min_volume": 1}) is False
    assert matches_metric_filters({"search_volume": None, "cpc": 1.2}, {"min_cpc": 1}) is True


def test_magic_tool_applies_volume_cpc_kd_intent_and_market_filters(client):
    high = _save(client, "coffee beans premium")
    mid = _save(client, "coffee beans value")
    low = _save(client, "coffee beans cheap")
    missing = _save(client, "coffee beans unknown")
    other_market = _save(client, "coffee beans uk", market="GB")
    _set_metrics(high["id"], volume=5000, cpc=2.5, difficulty=40, intent="transactional")
    _set_metrics(mid["id"], volume=800, cpc=1.1, difficulty=25, intent="commercial")
    _set_metrics(low["id"], volume=50, cpc=0.2, difficulty=10, intent="informational")
    _set_metrics(missing["id"], volume=None, cpc=None, intent="commercial")
    get_keyword_repository().metrics[str(missing["id"])]["difficulty"] = None
    _set_metrics(other_market["id"], volume=9000, cpc=3.0, difficulty=55, intent="transactional")

    min_volume = client.get("/api/module-01/magic-tool", params={"q": "coffee", "min_volume": 800})
    assert min_volume.status_code == 200
    assert {item["keyword"] for item in min_volume.json()["items"]} == {"coffee beans premium", "coffee beans value"}
    assert min_volume.json()["requested_filters"]["applied"] is True

    max_volume = client.get("/api/module-01/magic-tool", params={"q": "coffee", "max_volume": 800})
    assert {item["keyword"] for item in max_volume.json()["items"]} == {"coffee beans value", "coffee beans cheap"}

    min_cpc = client.get("/api/module-01/magic-tool", params={"q": "coffee", "min_cpc": 1.1})
    assert {item["keyword"] for item in min_cpc.json()["items"]} == {"coffee beans premium", "coffee beans value"}

    max_cpc = client.get("/api/module-01/magic-tool", params={"q": "coffee", "max_cpc": 1.1})
    assert {item["keyword"] for item in max_cpc.json()["items"]} == {"coffee beans value", "coffee beans cheap"}

    min_kd = client.get("/api/module-01/magic-tool", params={"q": "coffee", "min_difficulty": 25})
    assert {item["keyword"] for item in min_kd.json()["items"]} == {"coffee beans premium", "coffee beans value"}

    max_kd = client.get("/api/module-01/magic-tool", params={"q": "coffee", "max_difficulty": 25})
    assert {item["keyword"] for item in max_kd.json()["items"]} == {"coffee beans value", "coffee beans cheap"}

    intent = client.get("/api/module-01/magic-tool", params={"q": "coffee", "intent": "transactional"})
    assert {item["keyword"] for item in intent.json()["items"]} == {"coffee beans premium"}

    market = client.get("/api/module-01/magic-tool", params={"q": "coffee", "market": "GB"})
    assert {item["keyword"] for item in market.json()["items"]} == {"coffee", "coffee beans uk"}


def test_null_volume_and_cpc_are_not_treated_as_zero_unless_requested(client):
    measured = _save(client, "measured coffee")
    missing = _save(client, "missing coffee")
    zero = _save(client, "zero coffee")
    _set_metrics(measured["id"], volume=120, cpc=0.8, difficulty=20)
    _set_metrics(missing["id"], volume=None, cpc=None, difficulty=20)
    _set_metrics(zero["id"], volume=0, cpc=0, difficulty=20)

    default_min = client.get("/api/module-01/magic-tool", params={"q": "coffee", "min_volume": 0})
    default_names = {item["keyword"] for item in default_min.json()["items"]}
    assert "missing coffee" not in default_names
    assert "zero coffee" in default_names
    assert "measured coffee" in default_names

    default_cpc = client.get("/api/module-01/magic-tool", params={"q": "coffee", "min_cpc": 0})
    assert "missing coffee" not in {item["keyword"] for item in default_cpc.json()["items"]}

    treated = client.get(
        "/api/module-01/magic-tool",
        params={"q": "coffee", "max_volume": 0, "treat_null_as_zero": True},
    )
    treated_names = {item["keyword"] for item in treated.json()["items"]}
    assert "missing coffee" in treated_names
    assert "zero coffee" in treated_names
    assert "measured coffee" not in treated_names

    listed = client.get("/api/module-01/keywords", params={"q": "missing", "min_volume": 1})
    assert listed.json()["total"] == 0
    listed_zero = client.get(
        "/api/module-01/keywords",
        params={"q": "missing", "max_volume": 0, "treat_null_as_zero": True},
    )
    assert listed_zero.json()["total"] == 1
    assert listed_zero.json()["items"][0]["search_volume"] is None


def test_device_filter_does_not_invent_volume(client):
    saved = _save(client, "device coffee")
    _set_metrics(saved["id"], volume=None, cpc=None)
    result = client.get("/api/module-01/magic-tool", params={"q": "device", "device": "mobile"})
    assert result.status_code == 200
    assert result.json()["filters"]["device"] == "mobile"
    assert result.json()["filters"]["device_metrics"] == "unavailable"
    assert result.json()["items"][0]["search_volume"] is None
    assert result.json()["items"][0]["cpc"] is None
    listed = client.get("/api/module-01/keywords", params={"q": "device", "device": "desktop"})
    assert listed.json()["device"] == "desktop"
    assert listed.json()["device_metrics"] == "unavailable"
    assert listed.json()["items"][0]["volume_status"] == "unavailable"
