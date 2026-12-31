"""Authorized Google Ads Keyword Planner lookups through the REST API.

Search volume and CPC come from the Keyword Planner generateKeywordIdeas
method. Values are measured by Google and are never invented here.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

GOOGLE_ADS_API_BASE = "https://googleads.googleapis.com"
OAUTH_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
DEFAULT_API_VERSION = "v26"
DEFAULT_GEO_TARGET = "geoTargetConstants/2840"
DEFAULT_LANGUAGE = "languageConstants/1000"
BATCH_SIZE = 20
REQUIRED_ENV = (
    "GOOGLE_ADS_DEVELOPER_TOKEN",
    "GOOGLE_ADS_CLIENT_ID",
    "GOOGLE_ADS_CLIENT_SECRET",
    "GOOGLE_ADS_REFRESH_TOKEN",
    "GOOGLE_ADS_CUSTOMER_ID",
)
_TOKEN_CACHE: dict[str, Any] = {"access_token": None, "expires_at": 0.0}


class GoogleAdsApiError(RuntimeError):
    """Raised when Google Ads is configured but the live request fails."""


def _load_ads_env() -> None:
    """Pick up Google Ads credentials from backend/.env even if the server started earlier."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def _env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    _load_ads_env()
    return (os.getenv(name) or "").strip()


def google_ads_developer_token() -> str:
    return _env("GOOGLE_ADS_DEVELOPER_TOKEN")


def google_ads_customer_id() -> str:
    return _env("GOOGLE_ADS_CUSTOMER_ID").replace("-", "")


def google_ads_login_customer_id() -> str:
    return _env("GOOGLE_ADS_LOGIN_CUSTOMER_ID").replace("-", "")


def google_ads_api_version() -> str:
    version = _env("GOOGLE_ADS_API_VERSION") or DEFAULT_API_VERSION
    if not version.startswith("v"):
        version = f"v{version}"
    # v19 and earlier REST paths are sunset; Keyword Planner now uses v26.
    if version in {"v17", "v18", "v19", "v20", "v21"}:
        return DEFAULT_API_VERSION
    return version


def _resource_name(value: str, prefix: str, default: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return default
    if raw.startswith(prefix):
        return raw
    if raw.isdigit():
        return f"{prefix}{raw}"
    return raw


def google_ads_geo_target() -> str:
    return _resource_name(_env("GOOGLE_ADS_GEO_TARGET"), "geoTargetConstants/", DEFAULT_GEO_TARGET)


def google_ads_language() -> str:
    return _resource_name(_env("GOOGLE_ADS_LANGUAGE"), "languageConstants/", DEFAULT_LANGUAGE)


def google_ads_missing_fields() -> list[str]:
    return [name for name in REQUIRED_ENV if not _env(name)]


def google_ads_configured() -> bool:
    return not google_ads_missing_fields()


async def _access_token() -> str:
    cached = _TOKEN_CACHE["access_token"]
    if cached and time.monotonic() < _TOKEN_CACHE["expires_at"]:
        return str(cached)
    payload = {
        "client_id": _env("GOOGLE_ADS_CLIENT_ID"),
        "client_secret": _env("GOOGLE_ADS_CLIENT_SECRET"),
        "refresh_token": _env("GOOGLE_ADS_REFRESH_TOKEN"),
        "grant_type": "refresh_token",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(OAUTH_TOKEN_ENDPOINT, data=payload)
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleAdsApiError(f"Google OAuth returned a non-JSON response ({response.status_code})") from exc
    if response.status_code >= 400:
        raise GoogleAdsApiError(str(data.get("error_description") or data.get("error") or f"Google OAuth failed ({response.status_code})"))
    token = data.get("access_token")
    if not token:
        raise GoogleAdsApiError("Google OAuth did not return an access token")
    _TOKEN_CACHE["access_token"] = token
    _TOKEN_CACHE["expires_at"] = time.monotonic() + max(int(data.get("expires_in") or 3600) - 60, 60)
    return str(token)


def _micros_to_units(value: Any) -> float | None:
    try:
        return round(float(value) / 1_000_000.0, 2)
    except (TypeError, ValueError):
        return None


def parse_keyword_ideas(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize the generateKeywordIdeas response into measured metric rows."""
    rows: list[dict[str, Any]] = []
    for item in payload.get("results") or []:
        if not isinstance(item, dict):
            continue
        keyword = item.get("text") or item.get("keyword")
        metrics = item.get("keywordIdeaMetrics") or item.get("keyword_idea_metrics") or {}
        if not keyword:
            continue
        volume = metrics.get("avgMonthlySearches")
        if volume is None:
            volume = metrics.get("avg_monthly_searches")
        low = _micros_to_units(metrics.get("lowTopOfPageBidMicros") or metrics.get("low_top_of_page_bid_micros"))
        high = _micros_to_units(metrics.get("highTopOfPageBidMicros") or metrics.get("high_top_of_page_bid_micros"))
        average = _micros_to_units(metrics.get("averageCpcMicros") or metrics.get("average_cpc_micros"))
        cpc = average if average is not None else (
            round((low + high) / 2.0, 2) if low is not None and high is not None else low or high
        )
        variants = [
            str(variant)
            for variant in (item.get("closeVariants") or item.get("close_variants") or [])
            if variant
        ]
        rows.append(
            {
                "keyword": str(keyword),
                "close_variants": variants,
                "search_volume": int(volume) if volume is not None else None,
                "cpc": cpc,
                "cpc_low": low,
                "cpc_high": high,
                "competition": metrics.get("competition"),
            }
        )
    return rows


def index_keyword_metrics(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index measured rows by canonical keyword and close variants."""
    from modules.module_01_keyword_research.keywords_explorer.text_utils import normalize_keyword

    indexed: dict[str, dict[str, Any]] = {}
    for row in rows:
        names = [row.get("keyword"), *(row.get("close_variants") or [])]
        for name in names:
            key = normalize_keyword(str(name or ""))
            if key and key not in indexed:
                indexed[key] = row
    return indexed


async def _generate_keyword_ideas(keywords: list[str], *, token: str) -> dict[str, Any]:
    version = google_ads_api_version()
    customer = google_ads_customer_id()
    url = f"{GOOGLE_ADS_API_BASE}/{version}/customers/{customer}:generateKeywordIdeas"
    body: dict[str, Any] = {
        "keywordPlanNetwork": "GOOGLE_SEARCH",
        "includeAdultKeywords": False,
        "pageSize": 100,
        "language": google_ads_language(),
        "geoTargetConstants": [google_ads_geo_target()],
        "historicalMetricsOptions": {"includeAverageCpc": True},
        "keywordSeed": {"keywords": keywords},
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "developer-token": google_ads_developer_token(),
        "Content-Type": "application/json",
    }
    login_customer = google_ads_login_customer_id()
    if login_customer:
        headers["login-customer-id"] = login_customer
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.post(url, headers=headers, json=body)
    try:
        data = response.json()
    except ValueError as exc:
        raise GoogleAdsApiError(f"Google Ads returned a non-JSON response ({response.status_code})") from exc
    if response.status_code >= 400:
        detail = data.get("error", {}).get("message") if isinstance(data, dict) else None
        raise GoogleAdsApiError(detail or f"Google Ads request failed ({response.status_code})")
    if not isinstance(data, dict):
        raise GoogleAdsApiError("Google Ads returned an unexpected payload")
    return data


async def fetch_keyword_metrics(keywords: list[str]) -> list[dict[str, Any]]:
    """Fetch measured volume/CPC for up to the given keywords (batched by 20)."""
    unique: list[str] = []
    for keyword in keywords:
        text = (keyword or "").strip()
        if text and text not in unique:
            unique.append(text)
    if not unique:
        return []
    token = await _access_token()
    rows: list[dict[str, Any]] = []
    for start in range(0, len(unique), BATCH_SIZE):
        batch = unique[start : start + BATCH_SIZE]
        payload = await _generate_keyword_ideas(batch, token=token)
        rows.extend(parse_keyword_ideas(payload))
    return rows


async def keyword_metrics_lookup(keywords: list[str]) -> dict[str, Any]:
    """Public entry point with honest unavailable handling."""
    clean = [item.strip() for item in keywords if item and item.strip()]
    if not google_ads_configured():
        missing = google_ads_missing_fields()
        return {
            "status": "unavailable",
            "provider": "google_ads",
            "items": [],
            "missing": missing,
            "message": (
                "Google Ads credentials are missing. Search volume and CPC stay "
                "unavailable and are not invented. "
                f"Add {', '.join(missing)} in backend/.env."
            ),
            "disclaimer": (
                "Keyword Planner needs a developer token, customer ID, and OAuth "
                "client ID, client secret, and refresh token. A single API key cannot "
                "fetch search volume or CPC."
            ),
        }
    rows = await fetch_keyword_metrics(clean)
    return {
        "status": "available",
        "provider": "google_ads",
        "items": rows,
        "message": None,
        "disclaimer": (
            "Search volume and CPC are measured by Google Ads Keyword Planner. "
            "They are not internal estimates."
        ),
    }
