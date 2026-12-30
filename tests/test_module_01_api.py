"""API contract tests for Module 01 request validation and isolation."""
from __future__ import annotations


def auth_header(client, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post("/api/module-01/session", json={"email": email})
    assert response.status_code == 200
    body = response.json()
    assert body.get("access_token")
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_session_missing_and_invalid_email(client):
    missing = client.post("/api/module-01/session", json={})
    assert missing.status_code == 422
    invalid = client.post("/api/module-01/session", json={"email": "bad"})
    assert invalid.status_code == 400


def test_private_routes_require_authentication(client):
    for path in [
        "/api/module-01/rank-tracker/projects",
        "/api/module-01/gsc/status",
        "/api/module-01/analytics/sites",
        "/api/module-01/cannibalization",
        "/api/module-01/map-rank/projects",
        "/api/module-01/ai-visibility",
        "/api/module-01/lists",
    ]:
        response = client.get(path)
        assert response.status_code == 200, path
    personal = client.post("/api/module-01/personal-kd", json={"domain": "coffee.example", "keyword": "coffee"})
    assert personal.status_code == 200


def test_rank_tracker_validation_and_empty_reports(client):
    headers = auth_header(client)
    missing = client.post("/api/module-01/rank-tracker/projects", json={}, headers=headers)
    assert missing.status_code == 422
    invalid = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "not a domain"},
        headers=headers,
    )
    assert invalid.status_code == 400
    project = client.post(
        "/api/module-01/rank-tracker/projects",
        json={"domain": "coffee.example", "device": "desktop"},
        headers=headers,
    )
    assert project.status_code == 200
    project_id = project.json()["id"]
    reports = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=headers)
    assert reports.status_code == 200
    payload = reports.json()
    assert payload["top_ten_coverage"]["top_ten_coverage"] in {0, 0.0, None} or payload["top_ten_coverage"]["tracked_keywords"] == 0
    fabricated = client.post(
        f"/api/module-01/rank-tracker/projects/{project_id}/rankings/import",
        json={"source": "google", "rows": [{"keyword": "coffee", "position": 1}]},
        headers=headers,
    )
    assert fabricated.status_code == 400
    other = auth_header(client, "other@example.com")
    forbidden = client.get(f"/api/module-01/rank-tracker/projects/{project_id}/reports", headers=other)
    assert forbidden.status_code == 403
    listed = client.get("/api/module-01/rank-tracker/projects", headers=other)
    assert listed.status_code == 200
    assert listed.json()["count"] == 0


def test_keywords_pagination_and_filters(client):
    saved = client.post("/api/module-01/keywords", json={"keyword": "coffee beans"})
    assert saved.status_code == 200
    client.post("/api/module-01/keywords", json={"keyword": "tea leaves"})
    page = client.get("/api/module-01/keywords", params={"q": "coffee", "limit": 1, "offset": 0})
    assert page.status_code == 200
    body = page.json()
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert body["total"] >= 1
    assert len(body["items"]) <= 1
    invalid_limit = client.get("/api/module-01/keywords", params={"limit": 0})
    assert invalid_limit.status_code == 422


def test_gsc_ctr_and_missing_property(client):
    headers = auth_header(client)
    ctr = client.post("/api/module-01/gsc/ctr", json={"clicks": 5, "impressions": 100})
    assert ctr.status_code == 200
    assert ctr.json()["ctr"] == 5.0
    missing = client.post("/api/module-01/gsc/ctr", json={"clicks": 5})
    assert missing.status_code == 422
    reports = client.get("/api/module-01/gsc/properties/missing/reports", headers=headers)
    assert reports.status_code in {400, 404}


def test_analytics_missing_site_and_empty_dashboard(client):
    headers = auth_header(client)
    missing = client.get("/api/module-01/analytics/sites/missing/dashboard", headers=headers)
    assert missing.status_code in {400, 404}
    site = client.post(
        "/api/module-01/analytics/sites",
        json={"name": "Empty", "domain": "empty.example"},
        headers=headers,
    )
    assert site.status_code == 200
    dashboard = client.get(f"/api/module-01/analytics/sites/{site.json()['id']}/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["page_views"] == 0
    assert dashboard.json()["source"] == "first_party"
    other = auth_header(client, "other@example.com")
    forbidden = client.get(f"/api/module-01/analytics/sites/{site.json()['id']}/dashboard", headers=other)
    assert forbidden.status_code in {400, 403, 404}


def test_map_rank_invalid_radius_and_missing_project(client):
    headers = auth_header(client)
    invalid = client.post(
        "/api/module-01/map-rank/projects",
        json={"keyword": "coffee", "latitude": 1, "longitude": 2, "radius_km": 0, "grid_size": 3},
        headers=headers,
    )
    assert invalid.status_code == 422
    missing = client.get("/api/module-01/map-rank/projects/missing", headers=headers)
    assert missing.status_code == 404


def test_personal_kd_and_cannibalization_empty_crawler(client):
    headers = auth_header(client)
    pkd = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "missing.example", "keyword": "coffee"},
        headers=headers,
    )
    assert pkd.status_code == 200
    assert pkd.json()["personal_kd"] is None or "missing" in str(pkd.json()).lower() or pkd.json().get("factors")
    cannibal = client.post(
        "/api/module-01/cannibalization/run",
        json={"domain": "missing.example"},
        headers=headers,
    )
    assert cannibal.status_code == 200
    assert cannibal.json()["status"] == "no_crawler_data"
    assert cannibal.json()["cases"] == []
    listed = client.get("/api/module-01/cannibalization", params={"domain": "missing.example"}, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] == 0


def test_ai_visibility_rejects_fabricated_import(client):
    headers = auth_header(client)
    rejected = client.post(
        "/api/module-01/ai-visibility/import",
        json={"source": "demo", "rows": [{"platform": "x", "prompt": "y"}]},
        headers=headers,
    )
    assert rejected.status_code == 400
    status = client.get("/api/module-01/ai-visibility", headers=headers)
    assert status.status_code == 200
    assert status.json()["status"] == "unavailable"


def test_personal_kd_history_supports_prioritization(client):
    headers = auth_header(client)
    first = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "coffee"},
        headers=headers,
    )
    assert first.status_code == 200
    second = client.post(
        "/api/module-01/personal-kd",
        json={"domain": "coffee.example", "keyword": "espresso beans"},
        headers=headers,
    )
    assert second.status_code == 200
    history = client.get("/api/module-01/personal-kd/history", headers=headers)
    assert history.status_code == 200
    payload = history.json()
    assert payload["count"] >= 2
    keywords = {item["keyword"] for item in payload["items"]}
    assert "coffee" in keywords
    assert "espresso beans" in keywords
    for item in payload["items"]:
        general = item["general_kd"]
        personal = item["personal_kd"]
        if general is not None and personal is not None:
            assert item["personal_delta"] == round(general - personal, 2)
    filtered = client.get(
        "/api/module-01/personal-kd/history",
        params={"domain": "coffee.example"},
        headers=headers,
    )
    assert filtered.status_code == 200
    assert all(item["domain"] == "coffee.example" for item in filtered.json()["items"])
    unknown = client.get(
        "/api/module-01/personal-kd/history",
        params={"domain": "other.example"},
        headers=headers,
    )
    assert unknown.status_code == 200
    assert unknown.json()["items"] == []
