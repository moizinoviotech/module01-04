"""DataForSEO Labs volume/CPC and keyword ideas. Google Ads Keywords Data is opt-in only."""
from __future__ import annotations

import asyncio
import base64
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from modules.module_01_keyword_research.keywords_explorer.text_utils import normalize_keyword

DATAFORSEO_SEARCH_VOLUME_URL = "https://api.dataforseo.com/v3/keywords_data/google_ads/search_volume/live"
DATAFORSEO_KEYWORDS_FOR_KEYWORDS_URL = (
    "https://api.dataforseo.com/v3/keywords_data/google_ads/keywords_for_keywords/live"
)
DATAFORSEO_LABS_OVERVIEW_URL = "https://api.dataforseo.com/v3/dataforseo_labs/google/keyword_overview/live"
DATAFORSEO_LABS_IDEAS_URL = "https://api.dataforseo.com/v3/dataforseo_labs/google/keyword_ideas/live"
DATAFORSEO_BULK_KD_URL = "https://api.dataforseo.com/v3/dataforseo_labs/google/bulk_keyword_difficulty/live"
DATAFORSEO_DIFFICULTY_METHOD = "dataforseo_labs_google_bulk_keyword_difficulty"
DEFAULT_LOCATION_CODE = 2840
DEFAULT_LANGUAGE_CODE = "en"
BATCH_SIZE = 1000
IDEAS_SEED_LIMIT = 20
CACHE_TTL_SECONDS = 6 * 60 * 60
MARKET_LOCATION_CODES = {
    "US": 2840,
    "GB": 2826,
    "UK": 2826,
}

_CACHE: dict[str, tuple[float, Any]] = {}


class DataForSeoApiError(RuntimeError):
    """Raised when DataForSEO is configured but the live request fails."""


def _load_dataforseo_env() -> None:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def _env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if value:
        return value
    _load_dataforseo_env()
    return (os.getenv(name) or "").strip()


def dataforseo_credentials() -> tuple[str, str]:
    login = _env("DATAFORSEO_LOGIN")
    password = _env("DATAFORSEO_PASSWORD")
    if login and password:
        return login, password
    raw = _env("DATAFORSEO_API_KEY") or _env("DATAFORSEO_TOKEN")
    if ":" in raw:
        left, right = raw.split(":", 1)
        return left.strip(), right.strip()
    if raw:
        try:
            decoded = base64.b64decode(raw).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            decoded = ""
        if ":" in decoded:
            left, right = decoded.split(":", 1)
            return left.strip(), right.strip()
    return "", ""


def dataforseo_configured() -> bool:
    login, password = dataforseo_credentials()
    return bool(login and password)


def dataforseo_missing_fields() -> list[str]:
    if dataforseo_configured():
        return []
    missing = [name for name in ("DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD") if not _env(name)]
    if not _env("DATAFORSEO_API_KEY") and not _env("DATAFORSEO_TOKEN"):
        missing.append("DATAFORSEO_API_KEY")
    return missing or ["DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD"]


def use_google_ads_keywords_data() -> bool:
    return _env("DATAFORSEO_USE_GOOGLE_ADS_KEYWORDS").lower() in {"1", "true", "yes", "on"}


def dataforseo_location_code(market: str | None = None) -> int:
    key = str(market or "").strip().upper()
    if key in MARKET_LOCATION_CODES:
        return MARKET_LOCATION_CODES[key]
    raw = _env("DATAFORSEO_LOCATION_CODE")
    try:
        return int(raw) if raw else DEFAULT_LOCATION_CODE
    except ValueError:
        return DEFAULT_LOCATION_CODE


def dataforseo_language_code() -> str:
    return _env("DATAFORSEO_LANGUAGE_CODE") or DEFAULT_LANGUAGE_CODE


def reset_dataforseo_keyword_cache() -> None:
    _CACHE.clear()


def _cache_get(key: str) -> Any | None:
    hit = _CACHE.get(key)
    if not hit:
        return None
    stamp, value = hit
    if time.monotonic() - stamp > CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.monotonic(), value)


def _metrics_cache_key(keyword: str, market: str | None) -> str:
    return (
        "metrics|"
        f"{dataforseo_location_code(market)}|{dataforseo_language_code()}|"
        f"{normalize_keyword(keyword)}"
    )


def _ideas_cache_key(keywords: list[str], market: str | None, limit: int) -> str:
    seeds = "|".join(normalize_keyword(item) for item in keywords)
    return f"ideas|{dataforseo_location_code(market)}|{dataforseo_language_code()}|{limit}|{seeds}"


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _unique_keywords(keywords: list[str], *, cap: int | None = None) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for keyword in keywords:
        text = (keyword or "").strip()
        key = normalize_keyword(text)
        if not text or key in seen:
            continue
        seen.add(key)
        unique.append(text)
        if cap is not None and len(unique) >= cap:
            break
    return unique


def _iter_result_items(payload: Any):
    tasks = payload.get("tasks") if isinstance(payload, dict) else payload
    if not isinstance(tasks, list):
        return
    for task in tasks:
        if not isinstance(task, dict):
            continue
        for result in task.get("result") or []:
            if not isinstance(result, dict):
                continue
            nested = result.get("items")
            if isinstance(nested, list):
                for item in nested:
                    if isinstance(item, dict):
                        yield item
            else:
                yield result


def _unwrap_keyword_item(item: dict[str, Any]) -> dict[str, Any]:
    nested = item.get("keyword_data")
    if isinstance(nested, dict):
        return nested
    return item


def _keyword_info(item: dict[str, Any]) -> dict[str, Any]:
    info = item.get("keyword_info")
    return info if isinstance(info, dict) else {}


def _row_from_keyword_item(item: dict[str, Any]) -> dict[str, Any] | None:
    data = _unwrap_keyword_item(item)
    info = _keyword_info(data)
    keyword = data.get("keyword") or item.get("keyword") or item.get("spell")
    if not keyword:
        return None
    volume = _as_int(info.get("search_volume"))
    if volume is None:
        volume = _as_int(data.get("search_volume"))
    cpc = _as_float(info.get("cpc"))
    if cpc is None:
        cpc = _as_float(data.get("cpc"))
    if volume is None and cpc is None:
        return None
    monthly_source = info.get("monthly_searches") or data.get("monthly_searches") or []
    monthly = []
    for point in monthly_source:
        if not isinstance(point, dict):
            continue
        month_volume = _as_int(point.get("search_volume"))
        if month_volume is None:
            continue
        monthly.append(
            {
                "year": _as_int(point.get("year")),
                "month": _as_int(point.get("month")),
                "search_volume": month_volume,
            }
        )
    source = "dataforseo_labs" if info else "dataforseo_google_ads"
    return {
        "keyword": str(keyword),
        "search_volume": volume,
        "cpc": cpc,
        "competition": info.get("competition", data.get("competition")),
        "competition_index": _as_int(info.get("competition_index", data.get("competition_index"))),
        "monthly_searches": monthly,
        "source": source,
    }


def parse_dataforseo_keyword_rows(payload: Any) -> list[dict[str, Any]]:
    """Normalize DataForSEO Labs or Google Ads keyword results. Never invents values."""
    rows: list[dict[str, Any]] = []
    for item in _iter_result_items(payload):
        row = _row_from_keyword_item(item)
        if row:
            rows.append(row)
    return rows


def parse_dataforseo_keyword_difficulty(payload: Any) -> list[dict[str, Any]]:
    """Normalize DataForSEO Labs bulk Keyword Difficulty. Never invents values."""
    rows: list[dict[str, Any]] = []
    for item in _iter_result_items(payload):
        keyword = item.get("keyword")
        difficulty = _as_int(item.get("keyword_difficulty"))
        if not keyword or difficulty is None:
            continue
        rows.append(
            {
                "keyword": str(keyword),
                "difficulty": difficulty,
                "difficulty_status": "available",
                "difficulty_method": DATAFORSEO_DIFFICULTY_METHOD,
                "source": DATAFORSEO_DIFFICULTY_METHOD,
            }
        )
    return rows


def index_dataforseo_keyword_metrics(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = normalize_keyword(str(row.get("keyword") or ""))
        if key and key not in indexed:
            indexed[key] = row
    return indexed


def _dataforseo_status_code(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _dataforseo_status_ok(value: Any) -> bool:
    return _dataforseo_status_code(value) in {20000, 20001} or value is None


def _payload_error_message(payload: Any, fallback: str) -> str:
    if not isinstance(payload, dict):
        return fallback
    for task in payload.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        if not _dataforseo_status_ok(task.get("status_code")):
            return str(task.get("status_message") or fallback)
    message = payload.get("status_message") or payload.get("message")
    if message and str(message).strip().lower() not in {"ok", "ok."}:
        return str(message)
    return fallback


def _retryable_dataforseo_error(message: str, status: Any) -> bool:
    code = _dataforseo_status_code(status)
    if code in {400, 401, 402, 403, 40200, 40100, 40101}:
        return False
    text = str(message or "").lower()
    if "payment required" in text:
        return False
    return code in {40102, 50000, 50301, 50401} or "unavailable" in text or "timeout" in text


async def _post_dataforseo(url: str, body: dict[str, Any], *, retries: int = 0) -> dict[str, Any]:
    login, password = dataforseo_credentials()
    if not login or not password:
        raise DataForSeoApiError("DataForSEO credentials are missing")
    last_error = "DataForSEO request failed"
    for attempt in range(retries + 1):
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                auth=(login, password),
                headers={"Content-Type": "application/json"},
                json=[body],
            )
        try:
            payload = response.json() if response.content else {}
        except ValueError as exc:
            last_error = f"DataForSEO returned a non-JSON response ({response.status_code})"
            if attempt < retries:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise DataForSeoApiError(last_error) from exc
        if response.status_code >= 400:
            last_error = _payload_error_message(
                payload,
                f"DataForSEO request failed ({response.status_code})",
            )
            if attempt < retries and _retryable_dataforseo_error(last_error, response.status_code):
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise DataForSeoApiError(last_error)
        if not isinstance(payload, dict):
            raise DataForSeoApiError("DataForSEO returned an unexpected payload")
        status = payload.get("status_code")
        if not _dataforseo_status_ok(status):
            last_error = _payload_error_message(payload, f"DataForSEO error ({status})")
            if attempt < retries and _retryable_dataforseo_error(last_error, status):
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise DataForSeoApiError(last_error)
        task_error = None
        task_status = None
        for task in payload.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            task_status = task.get("status_code")
            if not _dataforseo_status_ok(task_status):
                task_error = str(task.get("status_message") or f"DataForSEO task error ({task_status})")
                break
        if task_error:
            last_error = task_error
            if attempt < retries and _retryable_dataforseo_error(task_error, task_status):
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise DataForSeoApiError(task_error)
        return payload
    raise DataForSeoApiError(last_error)


def _labs_task_body(keywords: list[str], market: str | None) -> dict[str, Any]:
    return {
        "keywords": keywords,
        "location_code": dataforseo_location_code(market),
        "language_code": dataforseo_language_code(),
        "include_serp_info": False,
        "include_clickstream_data": False,
    }


async def _fetch_labs_overview(keywords: list[str], market: str | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for start in range(0, len(keywords), BATCH_SIZE):
        batch = keywords[start : start + BATCH_SIZE]
        payload = await _post_dataforseo(
            DATAFORSEO_LABS_OVERVIEW_URL,
            _labs_task_body(batch, market),
        )
        rows.extend(parse_dataforseo_keyword_rows(payload))
    return rows


async def _fetch_ads_search_volume(keywords: list[str], market: str | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for start in range(0, len(keywords), BATCH_SIZE):
        batch = keywords[start : start + BATCH_SIZE]
        payload = await _post_dataforseo(
            DATAFORSEO_SEARCH_VOLUME_URL,
            {
                "keywords": batch,
                "location_code": dataforseo_location_code(market),
                "language_code": dataforseo_language_code(),
            },
        )
        parsed = parse_dataforseo_keyword_rows(payload)
        for row in parsed:
            row["source"] = "dataforseo_google_ads"
        rows.extend(parsed)
    return rows


async def fetch_dataforseo_keyword_metrics(
    keywords: list[str],
    *,
    market: str | None = None,
) -> list[dict[str, Any]]:
    unique = _unique_keywords(keywords)
    if not unique:
        return []
    rows: list[dict[str, Any]] = []
    missing: list[str] = []
    for keyword in unique:
        cached = _cache_get(_metrics_cache_key(keyword, market))
        if cached is None:
            missing.append(keyword)
        elif cached:
            rows.append(cached)
    if not missing:
        return rows
    fetched = await _fetch_labs_overview(missing, market)
    by_normalized = index_dataforseo_keyword_metrics(fetched)
    still_missing: list[str] = []
    for keyword in missing:
        item = by_normalized.get(normalize_keyword(keyword))
        if item:
            _cache_set(_metrics_cache_key(keyword, market), item)
            rows.append(item)
        else:
            still_missing.append(keyword)
    if still_missing and use_google_ads_keywords_data():
        ads_rows = await _fetch_ads_search_volume(still_missing, market)
        ads_index = index_dataforseo_keyword_metrics(ads_rows)
        remaining: list[str] = []
        for keyword in still_missing:
            item = ads_index.get(normalize_keyword(keyword))
            if item:
                _cache_set(_metrics_cache_key(keyword, market), item)
                rows.append(item)
            else:
                remaining.append(keyword)
        still_missing = remaining
    for keyword in still_missing:
        _cache_set(_metrics_cache_key(keyword, market), {})
    return rows


async def fetch_dataforseo_keyword_ideas(
    keywords: list[str],
    *,
    limit: int = 100,
    market: str | None = None,
) -> list[dict[str, Any]]:
    unique = _unique_keywords(keywords, cap=IDEAS_SEED_LIMIT)
    if not unique:
        return []
    cap = max(1, min(int(limit or 100), 200))
    cache_key = _ideas_cache_key(unique, market, cap)
    cached = _cache_get(cache_key)
    if cached is not None:
        return list(cached)
    payload = await _post_dataforseo(
        DATAFORSEO_LABS_IDEAS_URL,
        {
            **_labs_task_body(unique, market),
            "limit": cap,
        },
    )
    rows = parse_dataforseo_keyword_rows(payload)[:cap]
    for row in rows:
        row["source"] = "dataforseo_labs"
        _cache_set(_metrics_cache_key(str(row["keyword"]), market), row)
    if use_google_ads_keywords_data() and not rows:
        ads_payload = await _post_dataforseo(
            DATAFORSEO_KEYWORDS_FOR_KEYWORDS_URL,
            {
                "keywords": unique,
                "location_code": dataforseo_location_code(market),
                "language_code": dataforseo_language_code(),
                "sort_by": "search_volume",
            },
        )
        rows = parse_dataforseo_keyword_rows(ads_payload)[:cap]
        for row in rows:
            row["source"] = "dataforseo_google_ads"
            _cache_set(_metrics_cache_key(str(row["keyword"]), market), row)
    _cache_set(cache_key, list(rows))
    return rows


async def fetch_dataforseo_keyword_difficulty(
    keywords: list[str],
    *,
    market: str | None = None,
) -> list[dict[str, Any]]:
    unique = _unique_keywords(keywords)
    if not unique:
        return []
    rows: list[dict[str, Any]] = []
    for start in range(0, len(unique), BATCH_SIZE):
        batch = unique[start : start + BATCH_SIZE]
        payload = await _post_dataforseo(
            DATAFORSEO_BULK_KD_URL,
            {
                "keywords": batch,
                "location_code": dataforseo_location_code(market),
                "language_code": dataforseo_language_code(),
            },
        )
        rows.extend(parse_dataforseo_keyword_difficulty(payload))
    return rows


async def dataforseo_keyword_difficulty_lookup(
    keywords: list[str],
    *,
    market: str | None = None,
) -> dict[str, Any]:
    clean = [item.strip() for item in keywords if item and item.strip()]
    if not dataforseo_configured():
        missing = dataforseo_missing_fields()
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "missing": missing,
            "message": (
                "DataForSEO credentials are missing. Keyword difficulty stays unavailable "
                "and is not invented."
            ),
            "disclaimer": (
                "Keyword Difficulty comes from DataForSEO Labs bulk Keyword Difficulty when credentials are set."
            ),
        }
    try:
        rows = await fetch_dataforseo_keyword_difficulty(clean, market=market)
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "message": (
                "DataForSEO Keyword Difficulty is unavailable "
                f"({exc}). Values stay empty and are not invented."
            ),
            "disclaimer": (
                "Keyword Difficulty comes from DataForSEO Labs bulk Keyword Difficulty. "
                "It is not estimated here."
            ),
        }
    return {
        "status": "available" if rows else "unavailable",
        "provider": "dataforseo",
        "items": rows,
        "message": None if rows else (
            "DataForSEO returned no Keyword Difficulty for these keywords. "
            "Values stay empty and are not invented."
        ),
        "disclaimer": (
            "Keyword Difficulty comes from DataForSEO Labs Google bulk Keyword Difficulty (0-100). "
            "It is not an internal estimate and is not invented here."
        ),
    }


async def dataforseo_keyword_metrics_lookup(
    keywords: list[str],
    *,
    market: str | None = None,
) -> dict[str, Any]:
    clean = [item.strip() for item in keywords if item and item.strip()]
    if not dataforseo_configured():
        missing = dataforseo_missing_fields()
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "missing": missing,
            "message": (
                "DataForSEO credentials are missing. Search volume and CPC stay unavailable "
                "and are not invented. Add DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD, or DATAFORSEO_API_KEY, "
                "in backend/.env."
            ),
            "disclaimer": (
                "Search volume and CPC come from DataForSEO Labs Keyword Overview. "
                "They are not invented here."
            ),
        }
    try:
        rows = await fetch_dataforseo_keyword_metrics(clean, market=market)
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "message": (
                "DataForSEO search volume is unavailable "
                f"({exc}). Values stay empty and are not invented."
            ),
            "disclaimer": (
                "Search volume and CPC come from DataForSEO Labs Keyword Overview. "
                "They are not invented here."
            ),
        }
    return {
        "status": "available" if rows else "unavailable",
        "provider": "dataforseo",
        "items": rows,
        "message": None if rows else (
            "DataForSEO returned no measured volume or CPC for this keyword. "
            "Values stay empty and are not invented."
        ),
        "disclaimer": (
            "Search volume and CPC come from DataForSEO Labs Keyword Overview. "
            "They are not invented here."
        ),
    }


async def dataforseo_keyword_ideas_lookup(
    keywords: list[str],
    *,
    limit: int = 100,
    market: str | None = None,
) -> dict[str, Any]:
    clean = [item.strip() for item in keywords if item and item.strip()]
    if not dataforseo_configured():
        missing = dataforseo_missing_fields()
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "missing": missing,
            "message": (
                "DataForSEO credentials are missing. Keyword ideas stay unavailable "
                "and are not invented."
            ),
            "disclaimer": (
                "Keyword Explorer ideas come from DataForSEO Labs Keyword Ideas when credentials are set."
            ),
        }
    try:
        rows = await fetch_dataforseo_keyword_ideas(clean, limit=limit, market=market)
        source = "dataforseo_labs_keyword_ideas"
    except DataForSeoApiError as exc:
        return {
            "status": "unavailable",
            "provider": "dataforseo",
            "items": [],
            "source": "dataforseo_labs_keyword_ideas",
            "message": (
                "DataForSEO keyword ideas are unavailable "
                f"({exc}). Values stay empty and are not invented."
            ),
            "disclaimer": (
                "Keyword ideas, search volume, and CPC come from DataForSEO Labs. "
                "They are not invented here."
            ),
        }
    return {
        "status": "available" if rows else "unavailable",
        "provider": "dataforseo",
        "items": rows,
        "source": source,
        "message": None if rows else (
            "DataForSEO returned no keyword ideas with measured volume or CPC. "
            "Values stay empty and are not invented."
        ),
        "disclaimer": (
            "Keyword ideas, search volume, and CPC come from DataForSEO Labs Keyword Ideas. "
            "They are not invented here."
        ),
    }
