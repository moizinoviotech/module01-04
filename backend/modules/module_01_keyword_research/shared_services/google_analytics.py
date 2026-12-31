"""Authorized Google Analytics 4 report lookups. Never invents sessions or users."""
from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import jwt
from dotenv import load_dotenv

OAUTH_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GA_SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
OAUTH_ENV = ("GA_CLIENT_ID", "GA_CLIENT_SECRET", "GA_REFRESH_TOKEN")
DEFAULT_API_VERSION = "v1beta"
DEFAULT_DATE_RANGE_DAYS = 28
_TOKEN_CACHE: dict[str, Any] = {"access_token": None, "expires_at": 0.0}


class GoogleAnalyticsApiError(RuntimeError):
    """Raised when Google Analytics is configured but the live request fails."""


def _load_ga_env() -> None:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def _env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    _load_ga_env()
    return (os.getenv(name) or "").strip()


def ga_property_id() -> str:
    raw = _env("GA_PROPERTY_ID").replace("properties/", "")
    return raw


def ga_api_version() -> str:
    version = (_env("GA_API_VERSION") or DEFAULT_API_VERSION).strip().lstrip("/")
    if not version:
        return DEFAULT_API_VERSION
    return version if version.startswith("v") else f"v{version}"


def ga_data_base() -> str:
    return f"https://analyticsdata.googleapis.com/{ga_api_version()}"


def ga_admin_base() -> str:
    return f"https://analyticsadmin.googleapis.com/{ga_api_version()}"


def ga_date_range_days() -> int:
    raw = _env("GA_DATE_RANGE_DAYS")
    if not raw:
        return DEFAULT_DATE_RANGE_DAYS
    try:
        days = int(raw)
    except ValueError:
        return DEFAULT_DATE_RANGE_DAYS
    return days if days > 0 else DEFAULT_DATE_RANGE_DAYS


def _service_account_info() -> dict[str, Any] | None:
    raw_json = _env("GA_SERVICE_ACCOUNT_JSON")
    if raw_json:
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise GoogleAnalyticsApiError("GA_SERVICE_ACCOUNT_JSON is not valid JSON") from exc
        return data if isinstance(data, dict) else None
    path = _env("GA_SERVICE_ACCOUNT_FILE")
    if not path:
        return None
    file_path = Path(path)
    if not file_path.is_file():
        raise GoogleAnalyticsApiError("GA_SERVICE_ACCOUNT_FILE was not found")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def ga_oauth_configured() -> bool:
    return all(_env(name) for name in OAUTH_ENV)


def ga_service_account_configured() -> bool:
    try:
        info = _service_account_info()
    except GoogleAnalyticsApiError:
        return False
    return bool(info and info.get("client_email") and info.get("private_key"))


def ga_configured() -> bool:
    return ga_oauth_configured() or ga_service_account_configured()


def ga_missing_fields() -> list[str]:
    if ga_configured():
        missing = []
        if not ga_property_id():
            missing.append("GA_PROPERTY_ID")
        return missing
    missing = [name for name in OAUTH_ENV if not _env(name)]
    if _env("GA_API_KEY") and not ga_configured():
        missing.append("GA4 reports need OAuth or a service account; GA_API_KEY cannot read property data")
    return missing


def default_date_range(start: str | None = None, end: str | None = None) -> tuple[str, str]:
    end_date = (end or "").strip() or date.today().isoformat()
    start_date = (start or "").strip() or (date.today() - timedelta(days=ga_date_range_days() - 1)).isoformat()
    return start_date, end_date


async def _oauth_access_token() -> str:
    payload = {
        "client_id": _env("GA_CLIENT_ID"),
        "client_secret": _env("GA_CLIENT_SECRET"),
        "refresh_token": _env("GA_REFRESH_TOKEN"),
        "grant_type": "refresh_token",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(OAUTH_TOKEN_ENDPOINT, data=payload)
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleAnalyticsApiError(f"Google OAuth returned a non-JSON response ({response.status_code})") from exc
    if response.status_code >= 400:
        raise GoogleAnalyticsApiError(
            str(data.get("error_description") or data.get("error") or f"Google OAuth failed ({response.status_code})")
        )
    token = data.get("access_token")
    if not token:
        raise GoogleAnalyticsApiError("Google OAuth did not return an access token")
    _TOKEN_CACHE["expires_at"] = time.monotonic() + max(int(data.get("expires_in") or 3600) - 60, 60)
    return str(token)


async def _service_account_access_token() -> str:
    info = _service_account_info()
    if not info:
        raise GoogleAnalyticsApiError("Google Analytics service account is missing")
    now = int(time.time())
    assertion = jwt.encode(
        {
            "iss": info["client_email"],
            "scope": GA_SCOPE,
            "aud": OAUTH_TOKEN_ENDPOINT,
            "iat": now,
            "exp": now + 3600,
        },
        info["private_key"],
        algorithm="RS256",
    )
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            OAUTH_TOKEN_ENDPOINT,
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleAnalyticsApiError(
            f"Google service-account token returned a non-JSON response ({response.status_code})"
        ) from exc
    if response.status_code >= 400:
        raise GoogleAnalyticsApiError(
            str(data.get("error_description") or data.get("error") or f"Service account auth failed ({response.status_code})")
        )
    token = data.get("access_token")
    if not token:
        raise GoogleAnalyticsApiError("Google service account did not return an access token")
    _TOKEN_CACHE["expires_at"] = time.monotonic() + max(int(data.get("expires_in") or 3600) - 60, 60)
    return str(token)


async def ga_access_token() -> str:
    cached = _TOKEN_CACHE["access_token"]
    if cached and time.monotonic() < float(_TOKEN_CACHE["expires_at"] or 0):
        return str(cached)
    if ga_oauth_configured():
        token = await _oauth_access_token()
    elif ga_service_account_configured():
        token = await _service_account_access_token()
    else:
        raise GoogleAnalyticsApiError("Google Analytics credentials are missing")
    _TOKEN_CACHE["access_token"] = token
    return token


async def _ga_request(method: str, url: str, *, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = await ga_access_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.request(method, url, headers=headers, json=json_body)
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleAnalyticsApiError(f"Google Analytics returned a non-JSON response ({response.status_code})") from exc
    if response.status_code >= 400:
        error = data.get("error") if isinstance(data, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        raise GoogleAnalyticsApiError(message or f"Google Analytics request failed ({response.status_code})")
    if not isinstance(data, dict):
        raise GoogleAnalyticsApiError("Google Analytics returned an unexpected payload")
    return data


async def list_ga_properties() -> list[dict[str, str]]:
    data = await _ga_request("GET", f"{ga_admin_base()}/accountSummaries")
    properties: list[dict[str, str]] = []
    for account in data.get("accountSummaries") or []:
        if not isinstance(account, dict):
            continue
        for prop in account.get("propertySummaries") or []:
            if not isinstance(prop, dict):
                continue
            resource = str(prop.get("property") or "")
            property_id = resource.replace("properties/", "")
            if property_id:
                properties.append(
                    {
                        "property_id": property_id,
                        "display_name": str(prop.get("displayName") or property_id),
                    }
                )
    return properties


async def resolve_ga_property_id() -> str:
    configured = ga_property_id()
    if configured:
        return configured
    properties = await list_ga_properties()
    if len(properties) == 1:
        return properties[0]["property_id"]
    if not properties:
        raise GoogleAnalyticsApiError("No Google Analytics properties are visible to these credentials")
    names = ", ".join(f"{item['display_name']} ({item['property_id']})" for item in properties[:8])
    raise GoogleAnalyticsApiError(
        "Multiple Google Analytics properties are available. Set GA_PROPERTY_ID to one of: " + names
    )


def parse_run_report(
    payload: dict[str, Any],
    *,
    metric_names: list[str],
    dimension_names: list[str],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in payload.get("rows") or []:
        if not isinstance(item, dict):
            continue
        dimensions = item.get("dimensionValues") or []
        metrics = item.get("metricValues") or []
        dim_map = {
            dimension_names[index]: str((dimensions[index] or {}).get("value") or "")
            for index in range(min(len(dimension_names), len(dimensions)))
        }
        observed = dim_map.get("date")
        if observed and len(observed) == 8 and observed.isdigit():
            observed = f"{observed[:4]}-{observed[4:6]}-{observed[6:]}"
        dimension = next((name for name in dimension_names if name != "date"), None)
        dimension_value = dim_map.get(dimension) if dimension else "totals"
        for index, metric_name in enumerate(metric_names):
            if index >= len(metrics):
                continue
            raw = (metrics[index] or {}).get("value")
            try:
                metric_value = float(raw)
            except (TypeError, ValueError):
                continue
            rows.append(
                {
                    "observed_date": observed,
                    "metric_name": metric_name,
                    "dimension": dimension or "totals",
                    "dimension_value": dimension_value or "totals",
                    "metric_value": metric_value,
                }
            )
    totals = payload.get("totals") or []
    if not rows and totals and not dimension_names:
        metric_values = (totals[0] or {}).get("metricValues") or []
        for index, metric_name in enumerate(metric_names):
            if index >= len(metric_values):
                continue
            raw = (metric_values[index] or {}).get("value")
            try:
                metric_value = float(raw)
            except (TypeError, ValueError):
                continue
            rows.append(
                {
                    "observed_date": None,
                    "metric_name": metric_name,
                    "dimension": "totals",
                    "dimension_value": "totals",
                    "metric_value": metric_value,
                }
            )
    return rows


async def run_ga_report(
    property_id: str,
    *,
    metrics: list[str],
    dimensions: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    start_date, end_date = default_date_range(start, end)
    body: dict[str, Any] = {
        "metrics": [{"name": name} for name in metrics],
        "dateRanges": [{"startDate": start_date, "endDate": end_date}],
        "metricAggregations": ["TOTAL"],
        "limit": 100,
    }
    if dimensions:
        body["dimensions"] = [{"name": name} for name in dimensions]
    return await _ga_request(
        "POST",
        f"{ga_data_base()}/properties/{property_id}:runReport",
        json_body=body,
    )


async def fetch_ga_dashboard_rows(
    *,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    if not ga_configured():
        return {
            "status": "unavailable",
            "rows": [],
            "property_id": ga_property_id() or None,
            "message": (
                "Google Analytics credentials are missing. GA metrics stay unavailable and are not invented. "
                "Add GA_CLIENT_ID, GA_CLIENT_SECRET, GA_REFRESH_TOKEN or a service account, plus GA_PROPERTY_ID."
            ),
        }
    property_id = await resolve_ga_property_id()
    start_date, end_date = default_date_range(start, end)
    overview_metrics = ["activeUsers", "sessions", "screenPageViews", "keyEvents"]
    try:
        overview = await run_ga_report(property_id, metrics=overview_metrics, start=start_date, end=end_date)
    except GoogleAnalyticsApiError:
        overview_metrics = ["activeUsers", "sessions", "screenPageViews", "conversions"]
        overview = await run_ga_report(property_id, metrics=overview_metrics, start=start_date, end=end_date)
    reports = [
        (overview, overview_metrics, []),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions", "activeUsers", "screenPageViews"],
                dimensions=["date"],
                start=start_date,
                end=end_date,
            ),
            ["sessions", "activeUsers", "screenPageViews"],
            ["date"],
        ),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions"],
                dimensions=["sessionDefaultChannelGroup"],
                start=start_date,
                end=end_date,
            ),
            ["sessions"],
            ["sessionDefaultChannelGroup"],
        ),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions"],
                dimensions=["landingPage"],
                start=start_date,
                end=end_date,
            ),
            ["sessions"],
            ["landingPage"],
        ),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions"],
                dimensions=["deviceCategory"],
                start=start_date,
                end=end_date,
            ),
            ["sessions"],
            ["deviceCategory"],
        ),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions"],
                dimensions=["country"],
                start=start_date,
                end=end_date,
            ),
            ["sessions"],
            ["country"],
        ),
        (
            await run_ga_report(
                property_id,
                metrics=["sessions"],
                dimensions=["browser"],
                start=start_date,
                end=end_date,
            ),
            ["sessions"],
            ["browser"],
        ),
    ]
    rows: list[dict[str, Any]] = []
    for payload, metric_names, dimension_names in reports:
        rows.extend(parse_run_report(payload, metric_names=metric_names, dimension_names=dimension_names))
    return {
        "status": "available",
        "property_id": property_id,
        "date_range": {"start": start_date, "end": end_date},
        "rows": rows,
        "message": None,
        "disclaimer": "Google Analytics figures come from the GA4 Data API. First-party events stay separate.",
    }


def summarize_ga_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, float] = {}
    breakdowns: dict[str, dict[str, float]] = {}
    for row in rows:
        metric = str(row.get("metric_name") or "")
        dimension = str(row.get("dimension") or "totals")
        value = row.get("metric_value")
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if dimension == "totals" and metric:
            totals[metric] = totals.get(metric, 0.0) + number
            continue
        if metric != "sessions" or not dimension:
            continue
        bucket = breakdowns.setdefault(dimension, {})
        key = str(row.get("dimension_value") or "unknown")
        bucket[key] = bucket.get(key, 0.0) + number
    return {"totals": totals, "breakdowns": breakdowns}
