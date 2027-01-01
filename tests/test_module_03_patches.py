"""Tests for Module 03 AH-M07 SEO Patches."""
from __future__ import annotations

import pytest

from modules.module_03_technical_audit.bot_analytics.repository import reset_bot_repository
from modules.module_03_technical_audit.seo_patches.analysis import suggest_metadata_fixes, unified_diff
from modules.module_03_technical_audit.seo_patches.repository import reset_patch_repository
from modules.module_03_technical_audit.seo_patches.service import get_patches_service, reset_patches_service
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_03_patches():
    reset_store()
    reset_bot_repository()
    reset_patch_repository()
    reset_patches_service()
    yield


def page(url, title, meta="", h1=None, body=""):
    return {
        "url": url,
        "title": title,
        "meta_description": meta,
        "headings": {"h1": h1 or []},
        "body_text": body,
    }


def test_suggest_metadata_fixes_covers_issues():
    missing = suggest_metadata_fixes(page("https://a.example/x", "", body="Some content here"))
    fields = {item["field"]: item for item in missing}
    assert "title" in fields and fields["title"]["reason"] == "missing_title"
    assert fields["title"]["proposed_value"]
    assert "meta_description" in fields and fields["meta_description"]["reason"] == "missing_meta_description"

    long_title = "Word " * 30
    too_long = suggest_metadata_fixes(page("https://a.example/y", long_title, meta="short meta"))
    title_fixes = [item for item in too_long if item["field"] == "title"]
    assert title_fixes and title_fixes[0]["reason"] == "title_too_long"
    assert len(title_fixes[0]["proposed_value"]) <= 60
    assert all(item["field"] != "meta_description" for item in too_long)


def test_unified_diff_shows_change():
    diff = unified_diff("Old title", "New title", "title")
    assert "-Old title" in diff
    assert "+New title" in diff
    assert "current title" in diff and "proposed title" in diff


async def seed_pages():
    store = get_store()

    async def seed(url, hostname, title, meta, html):
        domain = await store.upsert_domain(hostname, url_count=1)
        url_row = await store.upsert_url(
            url, hostname=hostname, scheme="https", domain_id=domain["id"],
            crawl_status="fetched_successfully", inlink_count=0,
        )
        await store.upsert_page(
            url_row["id"], http_status=200, title=title, meta_description=meta,
            headings={}, html=html, final_url=url,
        )

    await seed("https://coffee.example/a", "coffee.example", "", "", "<html><body><p>Fresh coffee beans delivered</p></body></html>")
    await seed("https://coffee.example/b", "coffee.example", "Word " * 30, "fine", "<html><body><p>x</p></body></html>")


@pytest.mark.asyncio
async def test_suggest_creates_patches_from_crawl():
    await seed_pages()
    service = get_patches_service()
    result = await service.suggest("user-1", "coffee.example")
    assert result["suggestions_created"] >= 2
    listing = await service.list_patches("user-1")
    assert any(p["field"] == "title" and p["reason"] == "missing_title" for p in listing["patches"])
    # Running again does not duplicate open patches.
    again = await service.suggest("user-1", "coffee.example")
    assert again["suggestions_created"] == 0
    assert again["open_already"] >= 2


@pytest.mark.asyncio
async def test_full_workflow_diff_approve_apply_rollback():
    """Acceptance: preview a metadata diff, obtain approval, restore prior version on rollback."""
    service = get_patches_service()
    patch = await service.create(
        "user-1",
        {
            "page_url": "https://coffee.example/a",
            "field": "title",
            "current_value": "Old title",
            "proposed_value": "New title",
        },
    )
    assert patch["status"] == "suggested"

    # Diff preview before any decision.
    preview = await service.diff("user-1", patch["id"])
    assert "-Old title" in preview["diff"] and "+New title" in preview["diff"]
    assert preview["status"] == "suggested"

    # Apply without approval is rejected.
    with pytest.raises(Exception):
        await service.apply("user-1", patch["id"], None)

    approved = await service.approve("user-1", patch["id"], "Looks good")
    assert approved["status"] == "approved"

    applied = await service.apply("user-1", patch["id"], None)
    assert applied["status"] == "applied"
    assert applied["current_value"] == "New title"
    assert applied["previous_value"] == "Old title"

    # Rollback restores the prior version.
    rolled = await service.rollback("user-1", patch["id"], "Revert")
    assert rolled["status"] == "rolled_back"
    assert rolled["current_value"] == "Old title"

    # Double rollback is rejected.
    with pytest.raises(Exception):
        await service.rollback("user-1", patch["id"], None)


def test_api_workflow(client):
    create = client.post(
        "/api/module-03/seo-patches",
        json={
            "page_url": "https://tea.example/guide",
            "field": "meta_description",
            "current_value": "",
            "proposed_value": "Brew better tea at home",
        },
    )
    assert create.status_code == 200
    patch_id = create.json()["id"]

    diff = client.get(f"/api/module-03/seo-patches/{patch_id}/diff")
    assert diff.status_code == 200
    assert "Brew better tea" in diff.json()["diff"]

    apply_early = client.patch(f"/api/module-03/seo-patches/{patch_id}/apply", json={})
    assert apply_early.status_code == 400

    assert client.patch(f"/api/module-03/seo-patches/{patch_id}/approve", json={"notes": "ok"}).status_code == 200
    applied = client.patch(f"/api/module-03/seo-patches/{patch_id}/apply", json={})
    assert applied.status_code == 200
    assert applied.json()["previous_value"] == ""

    rolled = client.patch(f"/api/module-03/seo-patches/{patch_id}/rollback", json={})
    assert rolled.status_code == 200
    assert rolled.json()["current_value"] == ""

    bad_field = client.post(
        "/api/module-03/seo-patches",
        json={"page_url": "https://x.example/", "field": "h1", "current_value": "", "proposed_value": "y"},
    )
    assert bad_field.status_code == 400
