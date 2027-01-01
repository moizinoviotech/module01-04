"""Tests for Module 02 SE-M04 Backlink Risk Review & Outreach."""
from __future__ import annotations

import pytest

from modules.module_02_backlinks.backlink_gap.repository import get_gap_repository, reset_gap_repository
from modules.module_02_backlinks.backlink_gap.service import reset_gap_service
from modules.module_02_backlinks.risk_outreach.analysis import detect_risk_flags
from modules.module_02_backlinks.risk_outreach.repository import reset_risk_repository
from modules.module_02_backlinks.risk_outreach.service import get_risk_service, reset_risk_service
from modules.module_02_backlinks.unlinked.repository import get_unlinked_repository, reset_unlinked_repository
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_02_risk():
    reset_store()
    reset_gap_repository()
    reset_gap_service()
    reset_unlinked_repository()
    reset_risk_repository()
    reset_risk_service()
    yield


def link_row(source, target, anchor="", status="active", source_domain=None, target_domain=None, **extra):
    return {
        "user_id": "user-1",
        "domain": "coffee.example",
        "source_url": source,
        "target_url": target,
        "source_domain": source_domain or source.split("/")[2],
        "target_domain": target_domain or target.split("/")[2],
        "scope": "inbound",
        "link_type": "dofollow",
        "rel": "",
        "anchor_text": anchor,
        "status": status,
        "broken_reasons": extra.get("broken_reasons", []),
        "target_status": extra.get("target_status"),
    }


def test_detect_flags_covers_each_signal():
    rows = [
        link_row("https://news.example/a", "https://coffee.example/", status="broken", broken_reasons=["error_status"]),
        link_row("https://spammy.xyz/a", "https://coffee.example/", anchor="great coffee"),
        link_row("https://deals.example/a", "https://coffee.example/", anchor="buy cheap coffee now"),
    ]
    # sitewide: same source domain + anchor pointing at 5+ target domains
    for index in range(5):
        rows.append(
            link_row(
                f"https://network.example/p{index}",
                f"https://target{index}.example/",
                anchor="same anchor",
                source_domain="network.example",
                target_domain=f"target{index}.example",
            )
        )
    flags = detect_risk_flags(rows, {"news.example": {"score": 1.0}})
    types = {flag["flag_type"] for flag in flags}
    assert "broken_target" in types
    assert "suspicious_source_tld" in types
    assert "commercial_anchor" in types
    assert "sitewide_links" in types
    assert "weak_source" in types  # news.example strength 1.0 < 5


def test_detect_flags_never_verdicts():
    flags = detect_risk_flags([link_row("https://a.example/x", "https://coffee.example/", anchor="buy now")])
    assert flags and all(flag["status"] if "status" in flag else True for flag in flags)
    assert all("harmful" not in str(flag.get("signal_detail", {})).lower() for flag in flags)


@pytest.mark.asyncio
async def test_flag_queues_review_and_cannot_trigger_action_without_approval():
    gap_repo = get_gap_repository()
    await gap_repo.upsert_link_rows(
        [
            link_row("https://news.example/a", "https://coffee.example/home", status="broken", broken_reasons=["error_status"]),
            link_row("https://deals.example/b", "https://coffee.example/home", anchor="buy cheap beans"),
        ]
    )
    service = get_risk_service()
    report = await service.scan("user-1", "coffee.example")
    assert report["flags_found"] >= 2
    assert report["summary"]["flags_pending"] >= 2

    # THE GATE: a queued flag creates no removal/outreach action by itself.
    assert report["actions"] == []

    pending = [flag for flag in report["flags"] if flag["status"] == "pending"]
    broken_flag = next(flag for flag in pending if flag["flag_type"] == "broken_target")

    # Approving needs an explicit action type.
    with pytest.raises(Exception):
        await service.decide("user-1", broken_flag["id"], "approved", None, None)

    decided = await service.decide("user-1", broken_flag["id"], "approved", "removal_review", "Check with the site owner")
    assert decided["flag"]["status"] == "approved"
    assert decided["action"]["action_type"] == "removal_review"

    # A decided flag cannot be decided again.
    with pytest.raises(Exception):
        await service.decide("user-1", broken_flag["id"], "dismissed", None, None)

    # Dismiss closes the other flag without creating any action.
    other = next(flag for flag in pending if flag["id"] != broken_flag["id"])
    dismissed = await service.decide("user-1", other["id"], "dismissed", None, "Looks fine on inspection")
    assert dismissed["flag"]["status"] == "dismissed"
    assert dismissed["action"] is None

    refreshed = await service.report("user-1", "coffee.example")
    assert refreshed["summary"]["flags_approved"] == 1
    assert refreshed["summary"]["flags_dismissed"] == 1
    assert len(refreshed["actions"]) == 1


@pytest.mark.asyncio
async def test_outreach_pipeline_stages_persist():
    unlinked = get_unlinked_repository()
    mention = await unlinked.upsert_mention(
        user_id="user-1", brand="CoffeeCo", tracked_domain="coffee.example",
        page_url="https://news.example/story", page_domain="news.example",
        page_title="Story", mention_in=["body"], snippet="Mention",
    )
    prospect = await unlinked.upsert_prospect(
        user_id="user-1", competitor_domain="tea.example", source_domain="wiki.example",
        source_url="https://wiki.example/a", source_title="Wiki", competitor_url="https://tea.example/",
        anchor_text="tea", rel="", nofollow=False,
    )
    service = get_risk_service()

    moved = await service.move_outreach("user-1", "mentions", mention["id"], "contacted", None)
    assert moved["status"] == "contacted"
    moved = await service.move_outreach("user-1", "mentions", mention["id"], "replied", None)
    assert moved["status"] == "replied"
    moved = await service.move_outreach("user-1", "mentions", mention["id"], "linked", None)
    assert moved["status"] == "linked"

    moved = await service.move_outreach("user-1", "prospects", prospect["id"], "contacted", None)
    assert moved["status"] == "contacted"
    moved = await service.move_outreach("user-1", "prospects", prospect["id"], "placed", None)
    assert moved["status"] == "placed"

    with pytest.raises(Exception):
        await service.move_outreach("user-1", "prospects", prospect["id"], "archived", None)

    report = await service.report("user-1", "coffee.example")
    assert report["pipelines"]["mentions"]["linked"] == 1
    assert report["pipelines"]["prospects"]["placed"] == 1


def test_api_review_gate_and_pipeline(client):
    scan = client.post("/api/module-02/risk-outreach/scan", json={"domain": "coffee.example"})
    # No link intelligence rows yet for this domain: honest 400.
    assert scan.status_code == 400

    manual = client.post(
        "/api/module-02/risk-outreach/flags",
        json={
            "domain": "coffee.example",
            "source_url": "https://news.example/a",
            "target_url": "https://coffee.example/home",
            "notes": "Suspicious pattern",
        },
    )
    assert manual.status_code == 200
    assert manual.json()["status"] == "pending"

    report = client.get("/api/module-02/risk-outreach", params={"domain": "coffee.example"})
    assert report.status_code == 200
    body = report.json()
    assert body["actions"] == []  # queued, nothing triggered

    flag_id = body["flags"][0]["id"]
    approve_no_type = client.patch(
        f"/api/module-02/risk-outreach/flags/{flag_id}",
        json={"decision": "approved"},
    )
    assert approve_no_type.status_code == 400

    approved = client.patch(
        f"/api/module-02/risk-outreach/flags/{flag_id}",
        json={"decision": "approved", "action_type": "outreach_opportunity", "notes": "Worth an email"},
    )
    assert approved.status_code == 200
    assert approved.json()["action"]["action_type"] == "outreach_opportunity"

    again = client.patch(
        f"/api/module-02/risk-outreach/flags/{flag_id}",
        json={"decision": "dismissed"},
    )
    assert again.status_code == 400

    report_after = client.get("/api/module-02/risk-outreach", params={"domain": "coffee.example"}).json()
    assert len(report_after["actions"]) == 1
    action_id = report_after["actions"][0]["id"]
    done = client.patch(f"/api/module-02/risk-outreach/actions/{action_id}", json={"status": "done"})
    assert done.status_code == 200
