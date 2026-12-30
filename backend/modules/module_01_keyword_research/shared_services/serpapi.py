"""Authorized Google SERP lookup through SerpAPI. Never invents organic rows."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from dotenv import load_dotenv

from modules.module_01_keyword_research.keywords_explorer.text_utils import (
    domain_matches,
    normalize_domain,
    url_hostname,
)

SERPAPI_ENDPOINT = "https://serpapi.com/search.json"
SERPAPI_LOCATIONS_ENDPOINT = "https://serpapi.com/locations.json"
_LOCATION_CACHE: dict[str, list[dict[str, Any]]] = {}
COUNTRY_NAMES = {
    "US": "United States",
    "GB": "United Kingdom",
    "UK": "United Kingdom",
}
GOOGLE_DOMAINS = {
    "US": "google.com",
    "GB": "google.co.uk",
    "UK": "google.co.uk",
}


class SerpApiError(RuntimeError):
    """Raised when SerpAPI is configured but the live request fails."""


def _load_serp_env() -> None:
    """Pick up SERP keys from backend/.env even if the server started earlier."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return
    load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True)


def serp_api_key() -> str:
    key = (os.getenv("SERP_API_KEY") or os.getenv("SERPAPI_API_KEY") or "").strip()
    if key:
        return key
    _load_serp_env()
    return (os.getenv("SERP_API_KEY") or os.getenv("SERPAPI_API_KEY") or "").strip()


def serp_provider() -> str:
    provider = (os.getenv("SERP_PROVIDER") or "").strip()
    if not provider:
        _load_serp_env()
        provider = (os.getenv("SERP_PROVIDER") or "serpapi").strip()
    return provider.lower()


def serpapi_configured() -> bool:
    return bool(serp_api_key()) and serp_provider() in {"serpapi", "serp_api", "serp"}


def country_code(value: str | None) -> str:
    raw = (value or "US").strip()
    if raw.lower() in {"default", ""}:
        return "us"
    if len(raw) == 2:
        return raw.lower()
    aliases = {"united states": "us", "united kingdom": "gb"}
    return aliases.get(raw.lower(), "us")


def google_domain_for(country: str | None, override: str | None = None) -> str:
    if override and override.strip():
        return override.strip().lower()
    return GOOGLE_DOMAINS.get((country or "US").strip().upper(), "google.com")


def location_for(city: str | None = None, country: str | None = None, location: str | None = None) -> str | None:
    if location and location.strip():
        return location.strip()
    country_name = COUNTRY_NAMES.get((country or "").strip().upper())
    city_name = (city or "").strip()
    if city_name and country_name:
        return f"{city_name}, {country_name}"
    if city_name:
        return city_name
    return country_name


def _country_name(country: str | None) -> str | None:
    raw = (country or "").strip()
    if not raw:
        return COUNTRY_NAMES["US"]
    return COUNTRY_NAMES.get(raw.upper()) or raw


def _location_country_code(country: str | None) -> str:
    return country_code(country).upper()


async def lookup_locations(query: str, limit: int = 8) -> list[dict[str, Any]] | None:
    text = (query or "").strip()
    if not text:
        return []
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("SERP_LOCATION_LOOKUP") != "1":
        return None
    cache_key = f"{text.lower()}|{limit}"
    if cache_key in _LOCATION_CACHE:
        return list(_LOCATION_CACHE[cache_key])
    params = {"q": text, "limit": max(1, min(int(limit or 8), 10))}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(SERPAPI_LOCATIONS_ENDPOINT, params=params)
        payload = response.json()
    except Exception:
        return []
    rows = [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []
    _LOCATION_CACHE[cache_key] = rows
    return list(rows)


def choose_canonical_location(
    rows: list[dict[str, Any]],
    *,
    city: str | None = None,
    country: str | None = None,
) -> str | None:
    if not rows:
        return None
    wanted_country = _location_country_code(country)
    in_country = [
        row for row in rows
        if str(row.get("country_code") or "").upper() in {wanted_country, ""}
    ]
    pool = in_country or rows
    city_name = (city or "").strip().lower()
    if city_name:
        cities = [row for row in pool if str(row.get("target_type") or "") == "City"]
        exact = [
            row for row in cities
            if str(row.get("name") or "").strip().lower() == city_name
            or str(row.get("canonical_name") or "").strip().lower().startswith(f"{city_name},")
        ]
        if exact:
            return str(exact[0].get("canonical_name") or exact[0].get("name") or "") or None
        return None
    countries = [row for row in pool if str(row.get("target_type") or "") == "Country"]
    if countries:
        return str(countries[0].get("canonical_name") or countries[0].get("name") or "") or None
    return str(pool[0].get("canonical_name") or pool[0].get("name") or "") or None


async def resolve_search_location(
    *,
    city: str | None = None,
    country: str | None = None,
    location: str | None = None,
) -> dict[str, Any]:
    requested = location_for(city=city, country=country, location=location)
    country_name = _country_name(country)
    city_name = (city or "").strip()
    if not city_name and requested and "," in requested:
        city_name, _, maybe_country = requested.partition(",")
        city_name = city_name.strip()
        country_name = maybe_country.strip() or country_name
    if not requested:
        return {"location": None, "requested": None, "resolved": False, "warning": None}

    queries = [requested]
    if city_name:
        queries.append(city_name)
        if country_name:
            queries.append(f"{city_name}, {country_name}")
    elif country_name:
        queries.append(country_name)

    seen: set[str] = set()
    for query in queries:
        key = query.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        rows = await lookup_locations(query)
        if rows is None:
            return {"location": requested, "requested": requested, "resolved": False, "warning": None}
        canonical = choose_canonical_location(rows, city=city_name or None, country=country or country_name)
        if canonical:
            return {
                "location": canonical,
                "requested": requested,
                "resolved": True,
                "warning": None,
            }

    fallback = None
    if country_name:
        country_rows = await lookup_locations(country_name)
        if country_rows is None:
            return {"location": requested, "requested": requested, "resolved": False, "warning": None}
        fallback = choose_canonical_location(country_rows, country=country or country_name) or country_name
    warning = None
    if city_name and fallback:
        warning = (
            f'City "{city_name}" is not a supported Google location. '
            f'Rankings were collected for {fallback}. Update the city and recheck for a city-level search.'
        )
        return {"location": fallback, "requested": requested, "resolved": False, "warning": warning}
    return {"location": requested, "requested": requested, "resolved": False, "warning": warning}


def _organic_row(item: dict[str, Any], index: int) -> dict[str, Any]:
    link = item.get("link") or item.get("url")
    return {
        "position": item.get("position") or index,
        "title": item.get("title"),
        "url": link,
        "displayed_link": item.get("displayed_link"),
        "snippet": item.get("snippet"),
        "source": item.get("source"),
        "domain": url_hostname(link) or None,
    }


def serp_features_from_payload(payload: dict[str, Any]) -> list[str]:
    features: list[str] = []
    mapping = (
        ("answer_box", "featured_snippet"),
        ("knowledge_graph", "knowledge_graph"),
        ("related_questions", "people_also_ask"),
        ("local_results", "local_pack"),
        ("ads", "ads"),
        ("shopping_results", "shopping"),
        ("inline_videos", "video"),
        ("top_stories", "top_stories"),
        ("twitter_results", "twitter"),
    )
    for key, name in mapping:
        if payload.get(key):
            features.append(name)
    return features


def normalize_serp_payload(payload: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
    organic = [
        _organic_row(item, index)
        for index, item in enumerate(payload.get("organic_results") or [], start=1)
        if isinstance(item, dict)
    ]
    related_questions = []
    for item in payload.get("related_questions") or []:
        if isinstance(item, dict):
            related_questions.append(
                {
                    "question": item.get("question") or item.get("title"),
                    "snippet": item.get("snippet"),
                    "url": item.get("link"),
                }
            )
    related_searches = []
    for item in payload.get("related_searches") or []:
        if isinstance(item, dict) and item.get("query"):
            related_searches.append(item["query"])
        elif isinstance(item, str):
            related_searches.append(item)
    ads = []
    for item in payload.get("ads") or []:
        if isinstance(item, dict):
            ads.append(
                {
                    "position": item.get("position"),
                    "title": item.get("title"),
                    "url": item.get("link"),
                    "displayed_link": item.get("displayed_link"),
                    "snippet": item.get("snippet") or item.get("description"),
                }
            )
    local_results = payload.get("local_results")
    if isinstance(local_results, dict):
        local_places = local_results.get("places") or []
    elif isinstance(local_results, list):
        local_places = local_results
    else:
        local_places = []
    return {
        "status": "available",
        "provider": "serpapi",
        "query": query.get("q"),
        "location": query.get("location"),
        "hl": query.get("hl"),
        "gl": query.get("gl"),
        "google_domain": query.get("google_domain"),
        "device": query.get("device"),
        "organic_results": organic,
        "ads": ads,
        "related_questions": related_questions,
        "related_searches": related_searches,
        "local_results": [
            {
                "title": place.get("title"),
                "address": place.get("address"),
                "rating": place.get("rating"),
                "reviews": place.get("reviews"),
            }
            for place in local_places
            if isinstance(place, dict)
        ],
        "features": serp_features_from_payload(payload),
        "featured_snippet": bool(payload.get("answer_box")),
        "local_pack": bool(payload.get("local_results")),
        "search_information": {
            "total_results": (payload.get("search_information") or {}).get("total_results"),
            "query_displayed": (payload.get("search_information") or {}).get("query_displayed"),
        },
        "disclaimer": "Organic rows come from SerpAPI Google Search. Search volume and CPC stay unavailable.",
    }


def find_domain_ranking(organic_results: list[dict[str, Any]], domain: str) -> dict[str, Any] | None:
    target = normalize_domain(domain) or domain
    for row in organic_results:
        host = row.get("domain") or url_hostname(row.get("url"))
        if domain_matches(host, target, include_subdomains=True):
            return row
    return None


async def fetch_serpapi(params: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.get(SERPAPI_ENDPOINT, params=params)
    try:
        payload = response.json()
    except ValueError as exc:
        raise SerpApiError(f"SerpAPI returned a non-JSON response ({response.status_code})") from exc
    if response.status_code >= 400:
        detail = payload.get("error") if isinstance(payload, dict) else None
        raise SerpApiError(detail or f"SerpAPI request failed ({response.status_code})")
    if not isinstance(payload, dict):
        raise SerpApiError("SerpAPI returned an unexpected payload")
    if payload.get("error"):
        raise SerpApiError(str(payload["error"]))
    return payload


async def search_google(
    q: str,
    *,
    location: str | None = None,
    hl: str = "en",
    gl: str = "us",
    google_domain: str = "google.com",
    device: str | None = None,
    num: int = 10,
    start: int = 0,
) -> dict[str, Any]:
    query_text = (q or "").strip()
    if not query_text:
        raise ValueError("Search query is required")
    request_query = {
        "engine": "google",
        "q": query_text,
        "hl": (hl or "en").strip() or "en",
        "gl": country_code(gl),
        "google_domain": (google_domain or "google.com").strip() or "google.com",
        "num": max(1, min(int(num or 10), 100)),
        "start": max(0, int(start or 0)),
    }
    resolved = await resolve_search_location(location=location)
    resolved_location = resolved.get("location")
    if resolved_location:
        request_query["location"] = resolved_location
    if device in {"desktop", "mobile", "tablet"}:
        request_query["device"] = device
    if not serpapi_configured():
        return {
            "status": "unavailable",
            "provider": "serpapi",
            "query": query_text,
            "location": request_query.get("location"),
            "location_warning": resolved.get("warning"),
            "hl": request_query["hl"],
            "gl": request_query["gl"],
            "google_domain": request_query["google_domain"],
            "device": request_query.get("device"),
            "organic_results": [],
            "ads": [],
            "related_questions": [],
            "related_searches": [],
            "local_results": [],
            "features": [],
            "featured_snippet": None,
            "local_pack": None,
            "search_information": {},
            "message": "SERP_API_KEY is missing. Google results stay unavailable and are not invented.",
            "disclaimer": "Connect SerpAPI to fetch live Google results for any query.",
            "request_preview": f"{SERPAPI_ENDPOINT}?{urlencode({k: v for k, v in request_query.items()})}",
        }
    payload = await fetch_serpapi({**request_query, "api_key": serp_api_key()})
    normalized = normalize_serp_payload(payload, request_query)
    if resolved.get("warning"):
        normalized["location_warning"] = resolved["warning"]
    return normalized
