"""Authorized Google Search Console lookups. Never invents clicks or impressions."""
from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import jwt
from dotenv import load_dotenv

OAUTH_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
GSC_API_BASE = "https://www.googleapis.com/webmasters/v3"
OAUTH_ENV = ("GSC_CLIENT_ID", "GSC_CLIENT_SECRET", "GSC_REFRESH_TOKEN")
DEFAULT_DATE_RANGE_DAYS = 28
_TOKEN_CACHE: dict[str, Any] = {"access_token": None, "expires_at": 0.0}


class GoogleSearchConsoleApiError(RuntimeError):
    """Raised when Search Console is configured but the live request fails."""


def _load_gsc_env() -> None:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def _env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    _load_gsc_env()
    return (os.getenv(name) or "").strip()


def gsc_site_url() -> str:
    return _env("GSC_SITE_URL")


def gsc_date_range_days() -> int:
    raw = _env("GSC_DATE_RANGE_DAYS")
    if not raw:
        return DEFAULT_DATE_RANGE_DAYS
    try:
        days = int(raw)
    except ValueError:
        return DEFAULT_DATE_RANGE_DAYS
    return days if days > 0 else DEFAULT_DATE_RANGE_DAYS


def _service_account_info() -> dict[str, Any] | None:
    raw_json = _env("GSC_SERVICE_ACCOUNT_JSON")
    if raw_json:
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise GoogleSearchConsoleApiError("GSC_SERVICE_ACCOUNT_JSON is not valid JSON") from exc
        return data if isinstance(data, dict) else None
    path = _env("GSC_SERVICE_ACCOUNT_FILE")
    if not path:
        return None
    file_path = Path(path)
    if not file_path.is_file():
        raise GoogleSearchConsoleApiError("GSC_SERVICE_ACCOUNT_FILE was not found")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def gsc_oauth_configured() -> bool:
    return all(_env(name) for name in OAUTH_ENV)


def gsc_service_account_configured() -> bool:
    try:
        info = _service_account_info()
    except GoogleSearchConsoleApiError:
        return False
    return bool(info and info.get("client_email") and info.get("private_key"))


def gsc_configured() -> bool:
    return gsc_oauth_configured() or gsc_service_account_configured()


def gsc_missing_fields() -> list[str]:
    if gsc_configured():
        return []
    return [name for name in OAUTH_ENV if not _env(name)]


def default_date_range(start: str | None = None, end: str | None = None) -> tuple[str, str]:
    end_date = (end or "").strip() or date.today().isoformat()
    start_date = (start or "").strip() or (date.today() - timedelta(days=gsc_date_range_days() - 1)).isoformat()
    return start_date, end_date


async def _oauth_access_token() -> str:
    payload = {
        "client_id": _env("GSC_CLIENT_ID"),
        "client_secret": _env("GSC_CLIENT_SECRET"),
        "refresh_token": _env("GSC_REFRESH_TOKEN"),
        "grant_type": "refresh_token",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(OAUTH_TOKEN_ENDPOINT, data=payload)
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleSearchConsoleApiError(
            f"Google OAuth returned a non-JSON response ({response.status_code})"
        ) from exc
    if response.status_code >= 400:
        raise GoogleSearchConsoleApiError(
            str(data.get("error_description") or data.get("error") or f"Google OAuth failed ({response.status_code})")
        )
    token = data.get("access_token")
    if not token:
        raise GoogleSearchConsoleApiError("Google OAuth did not return an access token")
    _TOKEN_CACHE["expires_at"] = time.monotonic() + max(int(data.get("expires_in") or 3600) - 60, 60)
    return str(token)


async def _service_account_access_token() -> str:
    info = _service_account_info()
    if not info:
        raise GoogleSearchConsoleApiError("Search Console service account is missing")
    now = int(time.time())
    assertion = jwt.encode(
        {
            "iss": info["client_email"],
            "scope": GSC_SCOPE,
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
        raise GoogleSearchConsoleApiError(
            f"Google service-account token returned a non-JSON response ({response.status_code})"
        ) from exc
    if response.status_code >= 400:
        raise GoogleSearchConsoleApiError(
            str(data.get("error_description") or data.get("error") or f"Service account auth failed ({response.status_code})")
        )
    token = data.get("access_token")
    if not token:
        raise GoogleSearchConsoleApiError("Google service account did not return an access token")
    _TOKEN_CACHE["expires_at"] = time.monotonic() + max(int(data.get("expires_in") or 3600) - 60, 60)
    return str(token)


async def gsc_access_token() -> str:
    cached = _TOKEN_CACHE["access_token"]
    if cached and time.monotonic() < float(_TOKEN_CACHE["expires_at"] or 0):
        return str(cached)
    if gsc_oauth_configured():
        token = await _oauth_access_token()
    elif gsc_service_account_configured():
        token = await _service_account_access_token()
    else:
        raise GoogleSearchConsoleApiError("Search Console credentials are missing")
    _TOKEN_CACHE["access_token"] = token
    return token


async def _gsc_request(method: str, url: str, *, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = await gsc_access_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.request(method, url, headers=headers, json=json_body)
    try:
        data = response.json() if response.content else {}
    except ValueError as exc:
        raise GoogleSearchConsoleApiError(
            f"Search Console returned a non-JSON response ({response.status_code})"
        ) from exc
    if response.status_code >= 400:
        error = data.get("error") if isinstance(data, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        raise GoogleSearchConsoleApiError(message or f"Search Console request failed ({response.status_code})")
    if not isinstance(data, dict):
        raise GoogleSearchConsoleApiError("Search Console returned an unexpected payload")
    return data


def encode_site_url(site_url: str) -> str:
    return quote((site_url or "").strip(), safe="")


async def query_search_analytics(
    site_url: str,
    *,
    start: str,
    end: str,
    dimensions: list[str] | None = None,
    row_limit: int = 5000,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "startDate": start,
        "endDate": end,
        "rowLimit": max(1, min(int(row_limit), 25000)),
    }
    if dimensions:
        body["dimensions"] = dimensions
    return await _gsc_request(
        "POST",
        f"{GSC_API_BASE}/sites/{encode_site_url(site_url)}/searchAnalytics/query",
        json_body=body,
    )


def _metric_row(raw: dict[str, Any], *, observed_date: str, **fields: Any) -> dict[str, Any]:
    clicks = raw.get("clicks")
    impressions = raw.get("impressions")
    return {
        "observed_date": observed_date,
        "query": fields.get("query"),
        "page": fields.get("page"),
        "country": fields.get("country"),
        "device": fields.get("device"),
        "search_appearance": fields.get("search_appearance"),
        "clicks": int(clicks) if clicks is not None else None,
        "impressions": int(impressions) if impressions is not None else None,
        "position": raw.get("position"),
        "query_visibility": "visible" if fields.get("query") else ("anonymized" if "query" in fields else "visible"),
    }


def _rows_from_report(payload: dict[str, Any], dimensions: list[str], fallback_date: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in payload.get("rows") or []:
        if not isinstance(raw, dict):
            continue
        keys = list(raw.get("keys") or [])
        values = {name: keys[index] if index < len(keys) else None for index, name in enumerate(dimensions)}
        observed = str(values.get("date") or fallback_date)[:10]
        rows.append(
            _metric_row(
                raw,
                observed_date=observed,
                query=values.get("query"),
                page=values.get("page"),
                country=values.get("country"),
                device=values.get("device"),
                search_appearance=values.get("searchAppearance"),
            )
        )
    return rows


async def fetch_gsc_performance_rows(
    site_url: str,
    *,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any]:
    property_url = (site_url or gsc_site_url() or "").strip()
    if not gsc_configured():
        return {
            "status": "unavailable",
            "rows": [],
            "totals": {},
            "site_url": property_url or None,
            "message": (
                "Search Console credentials are missing. GSC rows stay unavailable and are not invented. "
                "Add GSC_CLIENT_ID, GSC_CLIENT_SECRET, and GSC_REFRESH_TOKEN."
            ),
        }
    if not property_url:
        return {
            "status": "unavailable",
            "rows": [],
            "totals": {},
            "site_url": None,
            "message": "A Search Console property URL is required before live rows can be fetched.",
        }
    start_date, end_date = default_date_range(start, end)
    totals_payload = await query_search_analytics(property_url, start=start_date, end=end_date, dimensions=None)
    totals_rows = totals_payload.get("rows") or []
    totals_raw = totals_rows[0] if totals_rows and isinstance(totals_rows[0], dict) else {}
    totals = {
        "clicks": int(totals_raw["clicks"]) if totals_raw.get("clicks") is not None else None,
        "impressions": int(totals_raw["impressions"]) if totals_raw.get("impressions") is not None else None,
    }
    reports = [
        (["query"], 5000),
        (["page"], 5000),
        (["device"], 50),
        (["country"], 250),
        (["date"], 90),
        (["searchAppearance"], 50),
    ]
    rows: list[dict[str, Any]] = []
    for dimensions, limit in reports:
        payload = await query_search_analytics(
            property_url,
            start=start_date,
            end=end_date,
            dimensions=dimensions,
            row_limit=limit,
        )
        rows.extend(_rows_from_report(payload, dimensions, end_date))
    return {
        "status": "available",
        "rows": rows,
        "totals": totals,
        "site_url": property_url,
        "date_range": {"start": start_date, "end": end_date},
        "message": f"Fetched {len(rows)} Search Console rows for {property_url}.",
    }
