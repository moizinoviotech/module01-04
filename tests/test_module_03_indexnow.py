"""Tests for Module 03 AH-M08 IndexNow."""
from __future__ import annotations

import pytest

import modules.module_03_technical_audit.indexnow.service as service_module
from modules.module_03_technical_audit.bot_analytics.repository import reset_bot_repository
from modules.module_03_technical_audit.indexnow.repository import reset_indexnow_repository
from modules.module_03_technical_audit.indexnow.service import get_indexnow_service, reset_indexnow_service
from modules.module_03_technical_audit.seo_patches.repository import reset_patch_repository


@pytest.fixture(autouse=True)
def isolated_module_03_indexnow(monkeypatch):
    reset_bot_repository()
    reset_patch_repository()
    reset_indexnow_repository()
    reset_indexnow_service()

    async def fake_key_check(host: str, key: str):
        return {"url": f"https://{host}/{key}.txt", "checked": True, "reachable": True, "http_status": 200, "body_matches_key": True}

    async def fake_submit(host, key, urls, action, key_location=None, engine="api.indexnow.org"):
        return {
            "engine": engine,
            "endpoint": f"https://{engine}/indexnow",
            "http_status": 200,
            "accepted": True,
            "response_body": "",
            "submitted_urls": len(urls),
        }

    monkeypatch.setattr(service_module, "check_key_file", fake_key_check)
    monkeypatch.setattr(service_module, "submit_urls", fake_submit)
    yield


@pytest.mark.asyncio
async def test_submission_records_response_only():
    service = get_indexnow_service()
    result = await service.submit(
        "user-1",
        {
            "host": "example.com",
            "key": "0123456789abcdef",
            "action": "added",
            "urls": ["https://example.com/a", "https://example.com/b"],
        },
    )
    submission = result["submission"]
    assert submission["http_status"] == 200
    assert submission["accepted"] is True
    assert submission["key_check"]["body_matches_key"] is True
    # A submission is not an indexing observation.
    report = await service.report("user-1")
    assert report["observations"] == []
    assert report["submissions"][0]["observed_indexing"] is None


@pytest.mark.asyncio
async def test_observation_recorded_separately_and_linked():
    """Acceptance: submission response and later observed indexing status are separate records."""
    service = get_indexnow_service()
    submitted = await service.submit(
        "user-1",
        {"host": "example.com", "key": "0123456789abcdef", "action": "updated", "urls": ["https://example.com/a"]},
    )
    submission_id = submitted["submission"]["id"]

    observation = await service.observe(
        "user-1",
        {"submission_id": submission_id, "url": "https://example.com/a", "indexing_status": "indexed", "source": "manual_check", "note": "Found in Bing"},
    )
    assert observation["indexing_status"] == "indexed"
    assert observation["submission_id"] == submission_id

    report = await service.report("user-1")
    assert report["summary"]["observations"] == 1
    assert report["summary"]["urls_observed_indexed"] == 1
    # The submission row now shows the observation, but the records stay separate.
    assert report["submissions"][0]["observed_indexing"] == {"indexed": 1}
    assert isinstance(report["observations"][0]["http_status"] if "http_status" in report["observations"][0] else report["observations"], list)

    # Updating the observation does not rewrite the submission response.
    await service.observe("user-1", {"url": "https://example.com/a", "indexing_status": "not_indexed", "source": "manual_check"})
    report_after = await service.report("user-1")
    assert report_after["summary"]["observations"] == 2
    assert report_after["submissions"][0]["http_status"] == 200  # untouched


@pytest.mark.asyncio
async def test_validation_rules():
    service = get_indexnow_service()
    with pytest.raises(Exception):
        await service.submit("user-1", {"host": "example.com", "key": "0123456789abcdef", "action": "added", "urls": ["https://other.com/x"]})
    with pytest.raises(Exception):
        await service.submit("user-1", {"host": "example.com", "key": "0123456789abcdef", "action": "renamed", "urls": ["https://example.com/x"]})
    with pytest.raises(Exception):
        await service.observe("user-1", {"url": "https://example.com/a", "indexing_status": "maybe"})
    with pytest.raises(Exception):
        await service.observe("user-1", {"url": "https://example.com/a", "indexing_status": "indexed", "submission_id": "missing-id"})


def test_api_flow(client):
    submit = client.post(
        "/api/module-03/indexnow/submit",
        json={
            "host": "example.com",
            "key": "0123456789abcdef",
            "action": "deleted",
            "urls": ["https://example.com/old-page"],
        },
    )
    assert submit.status_code == 200
    submission_id = submit.json()["submission"]["id"]

    observe = client.post(
        "/api/module-03/indexnow/observe",
        json={"submission_id": submission_id, "url": "https://example.com/old-page", "indexing_status": "not_indexed", "note": "Removed from SERPs"},
    )
    assert observe.status_code == 200

    report = client.get("/api/module-03/indexnow/report")
    assert report.status_code == 200
    body = report.json()
    assert body["summary"]["submissions"] == 1
    assert body["summary"]["observations"] == 1
    assert body["submissions"][0]["observed_indexing"] == {"not_indexed": 1}

    bad = client.post(
        "/api/module-03/indexnow/submit",
        json={"host": "example.com", "key": "0123456789abcdef", "action": "added", "urls": ["https://different.com/x"]},
    )
    assert bad.status_code == 400
