"""Tests for Module 02 SE-I08 Backlink & Link Building reports."""
from __future__ import annotations

import pytest

from modules.module_02_backlinks.backlink_gap.repository import get_gap_repository, reset_gap_repository
from modules.module_02_backlinks.backlink_gap.service import reset_gap_service
from modules.module_02_backlinks.reports.analysis import (
    data_quality,
    parse_bulk_domains,
    profile_from_rows,
    trend_from_runs,
)
from modules.module_02_backlinks.reports.service import get_reports_service, reset_reports_service
from shared.crawler.store import get_store, reset_store


@pytest.fixture(autouse=True)
def isolated_module_02_reports():
    reset_store()
    reset_gap_repository()
    reset_gap_service()
    reset_reports_service()
    yield


def link_row(source, target, anchor="", status="active", scope="inbound", link_type="dofollow"):
    return {
        "user_id": "user-1",
        "domain": "coffee.example",
        "source_url": source,
        "target_url": target,
        "source_domain": source.split("/")[2],
        "target_domain": target.split("/")[2],
        "scope": scope,
        "link_type": link_type,
        "rel": "",
        "anchor_text": anchor,
        "status": status,
        "broken_reasons": [],
        "target_status": None,
    }


def test_parse_bulk_domains_text_and_csv():
    assert parse_bulk_domains("python.org") == ["python.org"]
    assert parse_bulk_domains("python.org, djangoproject.com\nRUST-LANG.org , python.org") == [
        "python.org",
        "djangoproject.com",
        "rust-lang.org",
    ]
    csv_text = "domain\npython.org\ndjangoproject.com\n"
    assert parse_bulk_domains(csv_text) == ["python.org", "djangoproject.com"]
    csv_multi = "domain,notes\npython.org,keep\ndjangoproject.com,drop\n"
    assert parse_bulk_domains(csv_multi) == ["python.org", "djangoproject.com"]
    assert parse_bulk_domains("") == []
    assert parse_bulk_domains("no-dots-here") == []


def test_profile_from_rows_counts():
    rows = [
        link_row("https://a.example/1", "https://coffee.example/", scope="inbound"),
        link_row("https://a.example/2", "https://coffee.example/", scope="inbound", link_type="nofollow"),
        link_row("https://coffee.example/", "https://b.example/x", scope="outgoing"),
        link_row("https://coffee.example/", "https://c.example/y", scope="internal"),
        link_row("https://d.example/3", "https://coffee.example/old", status="lost", scope="inbound"),
        link_row("https://e.example/4", "https://coffee.example/bad", status="broken", scope="inbound"),
    ]
    profile = profile_from_rows("coffee.example", rows)
    assert profile["links_total"] == 5  # live rows: active + broken
    assert profile["scopes"] == {"internal": 1, "outgoing": 1, "inbound": 3}
    assert profile["link_types"] == {"dofollow": 4, "nofollow": 1}
    assert profile["broken"] == 1
    assert profile["lost"] == 1
    assert profile["linked_domains"] == {"outgoing": 1, "inbound": 2}


def test_trend_from_runs_is_chronological():
    runs = [
        {"created_at": "2026-12-31T10:00:00+00:00", "new_count": 2, "lost_count": 0, "broken_count": 1, "gap_count": 5},
        {"created_at": "2026-12-29T10:00:00+00:00", "new_count": 9, "lost_count": 1, "broken_count": 0, "gap_count": 3},
    ]
    trend = trend_from_runs(runs)
    assert trend[0]["date"] == "2026-12-29"
    assert trend[0]["new"] == 9
    assert trend[1]["new"] == 2


def test_data_quality_reports_coverage_and_limits():
    quality = data_quality(
        "coffee.example",
        [{"id": 1}],
        [{"created_at": "2026-12-31T10:00:00+00:00"}],
        {"pages": 10, "links": 20, "domains": 3},
    )
    assert quality["index_pages"] == 10
    assert quality["stored_rows"] == 1
    assert quality["rechecks"] == 1
    assert quality["freshness"] == "measured"
    assert "not the whole web" in quality["limitations"]


@pytest.mark.asyncio
async def test_bulk_report_reconciles_with_single_domain_report():
    """Acceptance: a bulk report and a single-domain report show identical numbers
    for the same domain because they share the snapshot and the computation."""
    gap_repo = get_gap_repository()
    await gap_repo.upsert_link_rows(
        [
            link_row("https://a.example/1", "https://coffee.example/"),
            link_row("https://b.example/2", "https://coffee.example/", link_type="nofollow"),
            link_row("https://coffee.example/", "https://tea.example/", scope="outgoing"),
        ]
    )
    service = get_reports_service()
    single = await service.single_report("user-1", "coffee.example")
    bulk = await service.bulk_report("user-1", "tea.example, coffee.example")

    single_profile = single["profile"]
    bulk_coffee = next(row for row in bulk["profiles"] if row["domain"] == "coffee.example")
    # Same computation over the same snapshot: every shared metric must match exactly.
    for key in ("links_total", "scopes", "link_types", "linked_domains", "broken", "lost", "new"):
        assert bulk_coffee[key] == single_profile[key], key
    assert single["reconciled"] and bulk["reconciled"]
    assert single["snapshot"] == "gap_snapshot"


@pytest.mark.asyncio
async def test_profile_falls_back_to_crawler_index():
    store = get_store()
    await store.upsert_link("https://news.example/story", "https://coffee.example/home", anchor_text="coffee")
    service = get_reports_service()
    single = await service.single_report("user-1", "coffee.example")
    assert single["snapshot"] == "crawler_index"
    assert single["profile"]["scopes"]["inbound"] == 1
    bulk = await service.bulk_report("user-1", "coffee.example")
    bulk_coffee = bulk["profiles"][0]
    for key in ("links_total", "scopes", "link_types", "linked_domains", "broken", "lost", "new"):
        assert bulk_coffee[key] == single["profile"][key], key


def test_api_profile_bulk_compare(client):
    profile = client.get("/api/module-02/reports/profile", params={"domain": "coffee.example"})
    assert profile.status_code == 200
    body = profile.json()
    assert body["profile"]["domain"] == "coffee.example"
    assert "quality" in body and "trend" in body

    bulk = client.post(
        "/api/module-02/reports/bulk",
        json={"domains": "coffee.example, tea.example"},
    )
    assert bulk.status_code == 200
    assert [row["domain"] for row in bulk.json()["profiles"]] == ["coffee.example", "tea.example"]

    compare = client.get(
        "/api/module-02/reports/compare",
        params={"left": "coffee.example", "right": "tea.example"},
    )
    assert compare.status_code == 200
    assert compare.json()["left"]["domain"] == "coffee.example"

    same = client.get(
        "/api/module-02/reports/compare",
        params={"left": "coffee.example", "right": "coffee.example"},
    )
    assert same.status_code == 400

    empty_bulk = client.post("/api/module-02/reports/bulk", json={"domains": "  "})
    assert empty_bulk.status_code == 400
